import React, { useState } from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import axios from '../../axios';
import WorkoutLogger from './WorkoutLogger';

jest.mock('../../axios', () => ({ get: jest.fn(), put: jest.fn(), post: jest.fn() }));
jest.mock('../player/UserContext', () => ({
    useUser: () => ({ user: { id: 4, timezone: 'America/New_York' } }),
}));
jest.mock('../common/IntroCoach', () => () => null);
jest.mock('../../native/nativeBridge', () => ({
    Native: { cancelAlert: jest.fn(), endLiveActivity: jest.fn() },
}));

const session = {
    revision: 'a'.repeat(64),
    session_id: 7, day_id: 1, day_name: 'Push', session_date: '2026-03-09T03:15:00Z',
    exercises: [
        { exercise_id: 10, name: 'Bench', tracking_type: 'reps', sets: [{ set_number: 2, weight: 85, reps: 6 }] },
        { exercise_id: 11, name: 'Plank', tracking_type: 'time', sets: [{ set_number: 1, duration_seconds: 35 }] },
    ],
};

function Logger(props) {
    const [editing, setEditing] = useState(null);
    return <WorkoutLogger program={{ program_id: 2 }} habitId={5} editingSession={editing}
        onEditSession={setEditing} {...props} />;
}

beforeEach(() => {
    axios.get.mockImplementation(async (url) => {
        if (url.endsWith('/session-context')) {
            return { data: { suggested_day_id: 2, last_session: session, today_sessions: [session] } };
        }
        if (url.endsWith('/program-details')) {
            return { data: [
                { day_id: 1, day_name: 'Push', exercise_id: 10, program_exercise_id: 1, exercise_name: 'Bench', sets: 3 },
                { day_id: 1, day_name: 'Push', exercise_id: 12, program_exercise_id: 2, exercise_name: 'Dip', sets: 2 },
                { day_id: 2, day_name: 'Pull', exercise_id: 13, program_exercise_id: 3, exercise_name: 'Row', sets: 3 },
            ] };
        }
        return { data: [] };
    });
});

test('opens the saved session, preserves sparse and removed sets, and adds a missed lift', async () => {
    axios.put.mockResolvedValue({ data: { session_id: 7 } });
    const onLogged = jest.fn();
    render(<Logger onLogged={onLogged} />);
    fireEvent.click(await screen.findByText('View & edit'));
    expect(screen.getByLabelText('Bench set 1 weight')).toHaveValue(null);
    expect(screen.getByLabelText('Bench set 2 weight')).toHaveValue(85);
    expect(screen.getByLabelText('Plank set 1 seconds')).toHaveValue(35);
    expect(screen.queryByText('Finish & log workout')).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Bench set 2 reps'), { target: { value: '8' } });
    fireEvent.change(screen.getByLabelText('Dip set 2 reps'), { target: { value: '3' } });
    fireEvent.click(screen.getByText('Save changes'));
    await waitFor(() => expect(onLogged).toHaveBeenCalledWith({ session_id: 7 }));
    expect(axios.post).not.toHaveBeenCalled();
    expect(axios.put).toHaveBeenCalledWith('/users/4/workout-sessions/7', {
        revision: session.revision,
        exercises: [
            { exercise_id: 10, sets: [{ set_number: 2, weight: 85, reps: 8, duration_seconds: null }] },
            { exercise_id: 12, sets: [{ set_number: 2, weight: 0, reps: 3, duration_seconds: null }] },
            { exercise_id: 11, sets: [{ set_number: 1, weight: 0, reps: 0, duration_seconds: 35 }] },
        ],
    });
});

test('a conflict keeps the draft until the user successfully reloads the matching session', async () => {
    const latest = {
        ...session, revision: 'b'.repeat(64),
        exercises: [{ ...session.exercises[0], sets: [{ set_number: 2, weight: 125, reps: 6 }] }],
    };
    axios.put.mockRejectedValueOnce({ response: { status: 409 } }).mockResolvedValueOnce({ data: latest });
    const onLogged = jest.fn();
    render(<Logger onLogged={onLogged} />);
    fireEvent.click(await screen.findByText('View & edit'));
    fireEvent.change(screen.getByLabelText('Bench set 2 reps'), { target: { value: '8' } });
    fireEvent.click(screen.getByText('Save changes'));
    expect(await screen.findByRole('alert')).toHaveTextContent('changed elsewhere');
    expect(screen.getByLabelText('Bench set 2 reps')).toHaveValue(8);
    expect(screen.queryByText('Save changes')).not.toBeInTheDocument();
    expect(onLogged).not.toHaveBeenCalled();

    axios.get.mockRejectedValueOnce(new Error('offline'));
    fireEvent.click(screen.getByText('Reload latest'));
    expect(await screen.findByText(/Could not reload/)).toBeInTheDocument();
    expect(screen.getByLabelText('Bench set 2 reps')).toHaveValue(8);

    axios.get.mockResolvedValueOnce({ data: { today_sessions: [{ ...session, session_id: 8 }, latest] } });
    fireEvent.click(screen.getByText('Reload latest'));
    await screen.findByText('Save changes');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Bench set 2 weight')).toHaveValue(125);
    expect(screen.getByLabelText('Bench set 2 reps')).toHaveValue(6);
    fireEvent.click(screen.getByText('Save changes'));
    await waitFor(() => expect(onLogged).toHaveBeenCalledWith(latest));
    expect(axios.put).toHaveBeenLastCalledWith('/users/4/workout-sessions/7',
        expect.objectContaining({ revision: latest.revision }));
});

test('failed save retains the edit, cancel restores an independent new workout', async () => {
    axios.put.mockRejectedValue({ response: { data: { detail: 'Only today’s workouts can be edited.' } } });
    render(<Logger />);
    fireEvent.change(await screen.findByLabelText('Row set 1 weight'), { target: { value: '65' } });
    fireEvent.click(screen.getByText('View & edit'));
    fireEvent.change(screen.getByLabelText('Bench set 2 weight'), { target: { value: '95' } });
    fireEvent.click(screen.getByText('Save changes'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Only today’s workouts can be edited.');
    expect(screen.getByLabelText('Bench set 2 weight')).toHaveValue(95);
    fireEvent.click(screen.getByText('Cancel edit'));
    expect(screen.getByLabelText('Row set 1 weight')).toHaveValue(65);
    fireEvent.click(screen.getByText('View & edit'));
    expect(screen.getByLabelText('Bench set 2 weight')).toHaveValue(85);
});

test('never offers same-day edits from yesterday’s logger', async () => {
    render(<Logger sessionDate="2026-03-07" />);
    expect(await screen.findByText('Finish & log workout')).toBeInTheDocument();
    expect(screen.queryByText('View & edit')).not.toBeInTheDocument();
});
