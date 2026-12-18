import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { deskService } from '../../services/deskService';
import { habitService } from '../../services/habitService';
import { useFeedback } from '../feedback/FeedbackContext';
import DetailSheet from '../today/DetailSheet';
import { useDesk } from './useDesk';
import { dateLabel, deskLists, keyFor, schedule, timeLabel } from './deskLists';
import { DeskHeader, Icon } from './DeskArt';
import DeskDialog from './DeskDialog';
import './Desk.css';

function Water({ row, progress, busy }) {
    return <div className="row water">
        <Icon name="drop" />
        <div className="water-name">Water<div className="track">
            <i style={{ width: row.count / row.goal * 100 + '%' }} />
        </div></div>
        <div className="counter">
            <button className="step" aria-label="Remove one glass" disabled={busy || !row.count}
                onClick={() => progress(row, row.count - 1)}><Icon name="minus" /></button>
            <span>{row.count} / {row.goal}</span>
            <button className="step" aria-label="Add one glass" disabled={busy}
                onClick={() => progress(row, row.count + 1)}><Icon name="plus" /></button>
        </div>
    </div>;
}

function Group({ id, title, count, children, action, list }) {
    return <section id={id} aria-label={title}>
        <div className="group">
            <div className="label"><h2>{title}</h2><span className="count">{count}</span></div>
            {action}
        </div>
        <div className="card" id={list}>{children}</div>
    </section>;
}

function detailLabel(habit, small) {
    if (habit.program_id) return small ? 'Try 1 set' : 'Workout';
    if (habit.habit_type === 'measurement') return 'Log value';
    if (small && habit.detail_kind === 'duration') return habit.bucket_key === 'mindfulness' ? 'Try 1 min' : 'Try 10 min';
    if (small) return 'Try 1 step';
    return habit.detail_kind === 'duration' ? 'Log time' : 'Details';
}

export default function DeskPage({ manage }) {
    const { board, refresh, write, busy, offline, error, clearError } = useDesk();
    const [view, setView] = useState(manage ? { kind: 'manage' } : null);
    const [expanded, setExpanded] = useState(false);
    const [smallDay, setSmallDay] = useState(null);
    const [latest, setLatest] = useState(null);
    const [notice, setNotice] = useState('');
    const { celebrateLogResult } = useFeedback();
    const navigate = useNavigate();
    const day = board?.today.date;
    const previousDay = useRef(day);
    const lists = board && deskLists(board);
    const left = lists ? lists.total - lists.done.length : 0;

    useEffect(() => {
        const title = document.title;
        document.title = (board ? left + ' left · ' : '') + 'Desk · Me v2';
        return () => { document.title = title; };
    }, [board, left]);

    useEffect(() => {
        if (previousDay.current && day !== previousDay.current) {
            setView(null);
            setLatest(null);
            setExpanded(false);
            setNotice('A new day has started.');
        }
        previousDay.current = day;
    }, [day]);

    if (!board) return <div className="today-page"><div className="today-error">
        {offline ? <><p>Could not load Desk.</p><button onClick={refresh}>Retry</button></> : 'Loading your day…'}
        <p><Link to="/">Back to Today</Link></p>
    </div></div>;

    const { today } = board;
    const { tasks, reminders, habits, done, upcoming, recurring } = lists;
    const recent = done.find(row => keyFor(row) === latest) || done[done.length - 1];
    const small = smallDay === day;
    const water = recurring.some(row => row.kind === 'water');

    function show(kind, row) {
        clearError();
        setNotice('');
        setView(kind ? { kind, row } : null);
    }

    async function save(row, item) {
        if (await write(() => deskService.save(day, row, item))) {
            show(null);
            if (item.start_date > day) setNotice('Saved for ' + dateLabel(item.start_date));
        }
    }

    async function remove(row) {
        if (await write(() => deskService.remove(day, row))) show(null);
    }

    async function progress(row, count) {
        if (await write(() => deskService.progress(day, row, count))) {
            if (count === row.goal) setLatest(keyFor(row));
            setNotice('');
        }
    }

    function detail(row) {
        if (row.kind) return show(row.kind, row);
        if (row.program_id) return navigate('/workout/log/' + row.id + '?desk=1');
        show(row.habit_type === 'measurement' ? 'measure' : 'detail', row);
    }

    async function log(row, payload = {}) {
        const saved = await write(async () => {
            if (row.completed_today) return habitService.updateLog(row.id, day, payload);
            const result = await habitService.logHabit(row.id, { ...payload, date: day });
            if (!result.already_logged) celebrateLogResult(result, { isBackfill: false });
        }, 'habits');
        if (saved) {
            setLatest(keyFor(row));
            show(null);
        }
    }

    function complete(row) {
        if (row.kind) return progress(row, 1);
        if (row.program_id || row.habit_type === 'measurement') return detail(row);
        log(row);
    }

    function undo(row) {
        if (row.kind) return progress(row, row.count - 1);
        if (window.confirm('Undo "' + row.name + '" for today?')) {
            write(() => habitService.deleteLog(row.id, day), 'habits');
        }
    }

    function openRow(row) {
        if (row.kind === 'water') return <Water key={row.id} row={row} busy={busy} progress={progress} />;
        const label = row.kind === 'task'
            ? row.start_date < day ? 'From ' + dateLabel(row.start_date) : timeLabel(row.time) || 'Edit'
            : detailLabel(row, small);
        return <div key={keyFor(row)} className="row">
            <button className="target" disabled={busy} aria-label={'Complete ' + row.name} onClick={() => complete(row)}>
                <i className="check" /><span>{row.name}</span>
            </button>
            {row.kind === 'reminder'
                ? row.weekdays.length < 7 && <span className="hint">{schedule(row)}</span>
                : <button className="tool details" aria-label={(row.kind ? 'Edit ' : 'Details for ') + row.name}
                    onClick={() => detail(row)}>{label}<Icon name="chevron" /></button>}
        </div>;
    }

    function undoButton(row) {
        return <button className="undo" disabled={busy} aria-label={'Undo ' + row.name} onClick={() => undo(row)}>Undo</button>;
    }

    const compact = lists.total > 12 || tasks.length > 0;
    const inPopup = window.opener && !window.opener.closed;
    return <>
        <div className={'desk-view' + (compact ? ' compact' : '') + (tasks.length ? ' with-tasks' : '')}>
            <div className="wall">
                <DeskHeader date={day} add={() => show('task')} manage={() => show('manage')} />
                <main onClickCapture={e => { if (e.detail > 1 && e.target.closest('.target, .undo')) e.stopPropagation(); }}>
                    {(offline || (error && !view)) && <div role="alert" className="issue">
                        {offline ? 'Desk could be out of date.' : error}
                        <button className="tool" onClick={() => { clearError(); refresh(); }}>Refresh</button>
                    </div>}
                    {notice && <div role="status" className="line status">{notice}
                        {upcoming.length > 0 && <button className="tool" onClick={() => show('upcoming')}>View upcoming</button>}
                    </div>}
                    {!!tasks.length && <Group id="once" title="One-off tasks" count={tasks.length + ' left'} list="openTasks">
                        {tasks.map(openRow)}
                    </Group>}
                    <Group id="primary" title="Core habits" list="habits"
                        count={today.day.completed + ' / ' + today.day.scheduled}
                        action={!!habits.length && <button className="tool" id="small" aria-pressed={small}
                            onClick={() => setSmallDay(small ? null : day)}>
                            <Icon name="leaf" />{small ? 'Small steps on' : 'Start small'}
                        </button>}>
                        {habits.length ? habits.map(openRow) : <div className="line status">
                            {today.day.is_complete ? <><Icon name="tick" />Day complete</> : 'No habits scheduled'}
                        </div>}
                    </Group>
                    <Group id="reminders" title="Reminders" list="tasks" count={reminders.length + ' left'}
                        action={<button className="tool" id="add" aria-label="Add reminder" onClick={() => show('reminder')}>
                            <Icon name="plus" />Add
                        </button>}>
                        {reminders.map(openRow)}
                        {!water && <button className="line status" onClick={() => show('water')}><Icon name="drop" />Add water counter</button>}
                        {water && !reminders.length && <div className="line status"><Icon name="tick" />All reminders done</div>}
                    </Group>
                    {!!done.length && <section id="finished" aria-label="Completed">
                        <div className="done-head">
                            <button className="tool" id="toggleDone" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                                <Icon name="chevron" />Done ({done.length})
                            </button>
                            {!expanded && <div id="latest"><span>{recent.name}</span>{undoButton(recent)}</div>}
                        </div>
                        {expanded && <div id="done" className="card">{done.map(row =>
                            <div className="row done" key={keyFor(row)}>
                                <Icon name="tick" /><span>{row.name}{row.kind === 'water' && ' · ' + row.count + ' glasses'}</span>
                                {!row.kind && row.habit_type !== 'measurement' && <button className="tool" onClick={() => detail(row)}>
                                    {row.program_id ? 'View workout' : 'Details'}
                                </button>}
                                {undoButton(row)}
                            </div>
                        )}</div>}
                    </section>}
                    <footer className="foot">
                        {upcoming.length ? <button className="tool" onClick={() => show('upcoming')}>Upcoming ({upcoming.length})</button>
                            : <span>{offline ? 'Check connection' : 'Desk view'}</span>}
                        {inPopup ? <button className="tool" onClick={() => window.opener?.focus()}>Show Today</button>
                            : <Link to="/">Back to Today</Link>}
                    </footer>
                </main>
            </div>
            {view && view.kind !== 'detail' && <DeskDialog key={view.kind + (view.row?.id || '')} view={view}
                lists={lists} day={day} show={show} close={() => show(null)} busy={busy} error={error}
                save={save} remove={remove} measure={(row, value) => log(row, { value })} />}
        </div>
        {view?.kind === 'detail' && <DetailSheet habit={view.row} existingLog={view.row.today_log} error={error}
            onClose={() => show(null)} onSubmit={payload => log(view.row, payload)} />}
    </>;
}
