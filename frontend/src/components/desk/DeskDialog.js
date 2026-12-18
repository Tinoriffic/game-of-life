import React, { useEffect, useRef, useState } from 'react';
import { Icon } from './DeskArt';
import { days, schedule } from './deskLists';

const titles = {
    manage: 'Reminders and tasks', upcoming: 'Upcoming tasks', water: 'Water counter',
    task: 'one-off task', reminder: 'reminder', remove: 'Remove item?', measure: 'Log measurement',
};

export default function DeskDialog({ view, show, close, lists, day, save, remove, measure, error, busy }) {
    const ref = useRef(null);
    const { kind, row } = view;
    const [name, setName] = useState(row?.name || '');
    const [date, setDate] = useState(row?.start_date || day);
    const [time, setTime] = useState(row?.time || '');
    const [weekdays, setWeekdays] = useState(row?.weekdays || days.map((_, index) => index));
    const [goal, setGoal] = useState(row?.goal || 8);
    const [value, setValue] = useState('');
    const title = ['task', 'reminder'].includes(kind)
        ? (row ? 'Edit ' : 'Add ') + titles[kind] : titles[kind];

    useEffect(() => {
        const dialog = ref.current;
        dialog.showModal();
        dialog.querySelector('input')?.focus();
        return () => dialog.close();
    }, []);

    const duplicate = [...lists.tasks, ...lists.upcoming, ...lists.recurring, ...lists.done].some(other =>
        other.kind === kind && other.id !== row?.id && other.name.toLowerCase() === name.trim().toLowerCase() &&
        (kind !== 'task' || (other.start_date === date && (other.time || '') === time)));
    const invalid = (kind === 'task' || kind === 'reminder') && (!name.trim() || duplicate || !weekdays.length);

    function submit(event) {
        event.preventDefault();
        if (busy || invalid) return;
        if (kind === 'measure') return measure(row, Number(value));
        if (kind === 'water') return save(row, { kind, goal: Number(goal) });
        if (kind === 'task') return save(row, { kind, name: name.trim(), start_date: date, time: time || null });
        save(row, { kind, name: name.trim(), weekdays });
    }

    const upcoming = lists.upcoming.length > 0 && <button className="action" onClick={() => show('upcoming')}>
        Upcoming tasks ({lists.upcoming.length})
    </button>;
    const entries = kind === 'upcoming' ? lists.upcoming : lists.recurring;
    const hasWater = lists.recurring.some(item => item.kind === 'water');

    return <dialog ref={ref} aria-labelledby="desk-dialog-title" onCancel={e => { e.preventDefault(); if (!busy) close(); }}>
        <header className="bar">
            <h2 id="desk-dialog-title">{title}</h2>
            <button className="tool" aria-label="Close" disabled={busy} onClick={close}><Icon name="x" /></button>
        </header>
        <fieldset disabled={busy}>
            {kind === 'manage' || kind === 'upcoming' ? <>
                {kind === 'manage' && <p>Reminders and tasks use no slots and leave XP, streaks and day completion alone.</p>}
                {entries.map(item => <button key={item.id} className="edit" onClick={() => show(item.kind, item)}>
                    <span>{item.name}</span><span className="sub">{schedule(item)}</span><Icon name="chevron" />
                </button>)}
                {kind === 'manage' && <>
                    <button className="action save" onClick={() => show('reminder')}>Add reminder</button>
                    {!hasWater && <button className="action" onClick={() => show('water')}>Add water counter</button>}
                    {upcoming}
                </>}
                {kind === 'upcoming' && !entries.length && <p>No upcoming tasks.</p>}
            </> : kind === 'remove' ? <>
                <p>Remove {row.name}{row.kind !== 'task' && ' from today and future days'}?</p>
                <button className="action danger" onClick={() => remove(row)}>Remove</button>
                <button className="action" onClick={() => show(row.kind, row)}>Cancel</button>
            </> : <>
                <form onSubmit={submit}>
                    {(kind === 'task' || kind === 'reminder') && <label>{kind === 'task' ? 'Task' : 'Reminder'}
                        <input required maxLength={80} value={name} onChange={e => setName(e.target.value)}
                            placeholder={kind === 'task' ? 'e.g. Haircut' : 'e.g. Creatine'} />
                    </label>}
                    {kind === 'task' && <>
                        <div className="when">
                            <label>Show from<input type="date" required value={date}
                                min={row?.start_date < day ? row.start_date : day} onChange={e => setDate(e.target.value)} /></label>
                            <label>Time (optional)<input type="time" value={time} onChange={e => setTime(e.target.value)} /></label>
                        </div>
                        <p className="task-hint">Stays on Desk until done. {time && 'No notification.'}</p>
                    </>}
                    {kind === 'water' && <label>Glasses per day<input type="number" required min="1" max="99"
                        value={goal} onChange={e => setGoal(e.target.value)} /></label>}
                    {kind === 'measure' && <label>{row.name} ({row.measurement_unit || 'value'})
                        <input type="number" step="any" required value={value} onChange={e => setValue(e.target.value)} /></label>}
                    {kind === 'reminder' && <fieldset><legend>Show on</legend>
                        <div id="days">{days.map((dayName, i) => <label key={dayName}>
                            <input type="checkbox" checked={weekdays.includes(i)} onChange={e => setWeekdays(
                                e.target.checked ? [...weekdays, i] : weekdays.filter(d => d !== i)
                            )} /><span>{dayName}</span>
                        </label>)}</div>
                        <div className="sub">{!weekdays.length ? 'Choose at least one day.' : weekdays.length === 7 ? 'Every day' : 'Selected weekdays'}</div>
                    </fieldset>}
                    {duplicate && <p>Already on your list.</p>}
                    <button className="action save" disabled={invalid}>
                        {kind === 'measure' ? 'Log value' : row ? 'Save changes' : kind === 'task' ? 'Add task' :
                            kind === 'water' ? 'Add water counter' : 'Add reminder'}
                    </button>
                </form>
                {row && kind !== 'measure' && <button className="action danger" onClick={() => show('remove', row)}>
                    Remove {kind === 'water' ? 'counter' : kind}
                </button>}
                {kind === 'task' && !row && upcoming}
            </>}
        </fieldset>
        {error && <div className="issue" role="alert">{error}</div>}
    </dialog>;
}
