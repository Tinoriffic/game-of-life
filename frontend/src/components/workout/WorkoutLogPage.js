import React, { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { habitService } from '../../services/habitService';
import { notifyChange } from '../../services/deskService';
import { useFeedback } from '../feedback/FeedbackContext';
import WorkoutLogger from './WorkoutLogger';
import ProgramBuilder from './ProgramBuilder';
import './WorkoutLogPage.css';

/**
 * Only a new workout can pay out the linked habit.
 */
const WorkoutLogPage = () => {
    const { habitId } = useParams();
    const [searchParams] = useSearchParams();
    const sessionDate = searchParams.get('date');   // YYYY-MM-DD when logging for a past day
    const navigate = useNavigate();
    const destination = searchParams.has('desk') ? '/?desk=1' : '/';
    const { celebrateLogResult, pushToast } = useFeedback();
    const [habit, setHabit] = useState(null);
    const [error, setError] = useState(null);
    const [editing, setEditing] = useState(false);
    const [editingSession, setEditingSession] = useState(null);
    const [reloadKey, setReloadKey] = useState(0);

    useEffect(() => {
        habitService.getHabits().then((habits) => {
            const found = habits.find((h) => String(h.id) === String(habitId));
            if (!found) { setError('Habit not found.'); return; }
            if (!found.program_id) { setError('This habit has no workout program attached.'); return; }
            setHabit(found);
        }).catch(() => setError('Could not load this workout.'));
    }, [habitId]);

    const onLogged = (sessionResult) => {
        const payout = sessionResult?.habit_payout;
        if (editingSession) {
            pushToast({ kind: 'daycomplete', text: 'Workout updated' });
        } else if (payout && !payout.already_logged) {
            celebrateLogResult(payout, {});
        } else {
            pushToast({ kind: 'daycomplete', text: 'Workout logged 💪' });
        }
        notifyChange();
        navigate(destination);
    };

    const close = () => navigate(destination);

    if (error) {
        return (
            <div className="workout-log-page">
                <div className="wl-error">{error}</div>
                <button className="wl-back" onClick={close}>← Back to Today</button>
            </div>
        );
    }
    if (!habit) {
        return <div className="workout-log-page"><div className="wl-loading">Loading workout…</div></div>;
    }

    return (
        <div className="workout-log-page">
            <header className="wl-header">
                <button className="wl-back" onClick={close} aria-label="Back to Today">←</button>
                <div className="wl-title">{habit.icon} {habit.name}</div>
                {!editingSession && (
                    <button className="wl-edit" onClick={() => setEditing(true)}>Edit program</button>
                )}
            </header>
            {sessionDate && (
                <div className="wl-backfill-note">
                    Logging for{' '}
                    {new Date(`${sessionDate}T12:00:00`).toLocaleDateString(undefined, {
                        weekday: 'long', month: 'short', day: 'numeric'
                    })}
                </div>
            )}
            <WorkoutLogger
                key={reloadKey}
                program={{ program_id: habit.program_id, name: habit.name }}
                habitId={habit.id}
                sessionDate={sessionDate}
                editingSession={editingSession}
                onEditSession={setEditingSession}
                onLogged={onLogged}
                onClose={close}
            />
            {editing && (
                <ProgramBuilder
                    mode="edit"
                    programId={habit.program_id}
                    onSaved={() => { setEditing(false); setReloadKey((k) => k + 1); pushToast({ kind: 'daycomplete', text: 'Program updated' }); }}
                    onClose={() => setEditing(false)}
                />
            )}
        </div>
    );
};

export default WorkoutLogPage;
