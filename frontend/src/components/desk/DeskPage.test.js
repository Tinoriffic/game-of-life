import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { deskService } from '../../services/deskService';
import { habitService } from '../../services/habitService';
import DeskPage from './DeskPage';
import { deskLists } from './deskLists';

jest.mock('../../services/deskService', () => ({
    deskService: { read: jest.fn(), save: jest.fn(), progress: jest.fn() },
    notifyChange: jest.fn(), watchChanges: () => () => {},
}));
jest.mock('../../services/habitService', () => ({ habitService: { getToday: jest.fn(), logHabit: jest.fn() } }));
jest.mock('../feedback/FeedbackContext', () => ({ useFeedback: () => ({ celebrateLogResult: jest.fn() }) }));
jest.mock('../../hooks/useForegroundRefresh', () => ({ useForegroundRefresh: jest.fn() }));
jest.mock('../today/DetailSheet', () => () => null);

const today = {
    date: '2026-12-18', weekday: 4, day: { completed: 1, scheduled: 1, is_complete: true },
    habits_today: [
        { id: 1, name: 'Meditate', completed_today: true },
        { id: 2, name: 'Off day', cadence_type: 'weekdays', weekdays: [0] },
    ],
};
const task = { id: 1, kind: 'task', start_date: today.date, time: null, name: 'Dentist', count: 0, goal: 1, revision: 1 };

beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
    HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
    habitService.getToday.mockResolvedValue(today);
    deskService.read.mockResolvedValue({ date: today.date, items: [task] });
});

function renderDesk() {
    render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><DeskPage /></MemoryRouter>);
    return screen.findByText('Day complete');
}

test('orders timed tasks first and separates earlier tasks, future tasks, off days and done', () => {
    const result = deskLists({ today, items: [
        task, { ...task, id: 2, start_date: '2026-12-19' }, { ...task, id: 3, start_date: '2026-12-17' },
        { ...task, id: 4, time: '15:30' }, { ...task, id: 5, time: '08:30' },
        { id: 6, kind: 'reminder', name: 'Wash face', weekdays: [2], goal: 1, count: 0 },
    ] });
    expect(result.tasks.map(row => row.id)).toEqual([5, 4, 1, 3]);
    expect(result.upcoming.map(row => row.id)).toEqual([2]);
    expect(result.done).toEqual([today.habits_today[0]]);
    expect(result.reminders).toEqual([]);
    expect(result.habits).toEqual([]);
});

test('a task check and undo never enter habit logging', async () => {
    await renderDesk();
    const done = { ...task, count: 1, revision: 2 };
    deskService.progress.mockResolvedValueOnce(done).mockResolvedValueOnce({ ...task, revision: 3 });
    fireEvent.click(await screen.findByLabelText('Complete Dentist'));
    fireEvent.click(await screen.findByLabelText('Undo Dentist'));
    expect(await screen.findByLabelText('Complete Dentist')).toBeInTheDocument();
    expect(deskService.progress).toHaveBeenLastCalledWith(today.date, done, 0);
    expect(habitService.logHabit).not.toHaveBeenCalled();
    expect(screen.getByText('Day complete')).toBeInTheDocument();
});

test('a refresh while editing preserves the draft and the original revision on conflict', async () => {
    await renderDesk();
    fireEvent.click(await screen.findByLabelText('Edit Dentist'));
    fireEvent.change(screen.getByLabelText('Task'), { target: { value: 'Call dentist' } });
    deskService.read.mockResolvedValue({ date: today.date, items: [{ ...task, name: 'Dentist moved', revision: 2 }] });
    fireEvent(window, new Event('online'));
    await screen.findByText('Dentist moved');
    expect(screen.getByLabelText('Task')).toHaveValue('Call dentist');
    deskService.save.mockRejectedValueOnce({ response: { status: 409, data: { detail: 'Changed elsewhere' } } });
    fireEvent.click(screen.getByText('Save changes'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Changed elsewhere');
    expect(deskService.save).toHaveBeenCalledWith(today.date, task, expect.objectContaining({ name: 'Call dentist' }));
    await waitFor(() => expect(screen.getByLabelText('Task')).toHaveValue('Call dentist'));
});

test('a scheduled task stays in Upcoming until its date', async () => {
    await renderDesk();
    const future = { ...task, id: 3, name: 'Haircut', start_date: '2026-12-22', time: '11:45' };
    deskService.save.mockResolvedValueOnce(future);
    fireEvent.click(await screen.findByText('Add task'));
    fireEvent.change(screen.getByLabelText('Task'), { target: { value: future.name } });
    fireEvent.change(screen.getByLabelText('Show from'), { target: { value: future.start_date } });
    fireEvent.change(screen.getByLabelText('Time (optional)'), { target: { value: future.time } });
    fireEvent.submit(screen.getByLabelText('Task').form);
    expect(await screen.findByText('Upcoming (1)')).toBeInTheDocument();
    expect(screen.queryByLabelText('Complete Haircut')).not.toBeInTheDocument();
    expect(deskService.save).toHaveBeenCalledWith(today.date, undefined,
        { kind: 'task', name: future.name, start_date: future.start_date, time: future.time });
});
