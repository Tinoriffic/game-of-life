export const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function dateLabel(date) {
    return new Date(date + 'T12:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export function timeLabel(time) {
    if (!time) return '';
    const [hour, minute] = time.split(':').map(Number);
    return new Date(2000, 0, 1, hour, minute).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
}

export function schedule(row) {
    if (row.kind === 'task') return [dateLabel(row.start_date), timeLabel(row.time)].filter(Boolean).join(' · ');
    if (row.kind === 'water') return row.goal + ' glasses daily';
    return row.weekdays.length === 7 ? 'Daily' : row.weekdays.map(day => days[day]).join(' ');
}

export const keyFor = row => (row.kind || 'habit') + '-' + row.id;

export function deskLists({ today, items }) {
    const habits = today.habits_today.filter(h =>
        h.cadence_type !== 'weekdays' || h.weekdays?.includes(today.weekday));
    const order = row => row.start_date === today.date ? row.time || '24:00' : 'from ' + row.start_date;
    const tasks = items.filter(row => row.kind === 'task' && row.start_date <= today.date)
        .sort((a, b) => order(a).localeCompare(order(b)));
    const upcoming = items.filter(row => row.kind === 'task' && row.start_date > today.date)
        .sort((a, b) => a.start_date.localeCompare(b.start_date) || (a.time || '24:00').localeCompare(b.time || '24:00'));
    const recurring = items.filter(row => row.kind !== 'task').sort((a, b) => (b.kind === 'water') - (a.kind === 'water'));
    const reminders = recurring.filter(row => !row.weekdays || row.weekdays.includes(today.weekday));
    const pending = row => row.kind ? row.count < row.goal : !row.completed_today;
    const done = [...tasks, ...habits, ...reminders].filter(row => !pending(row));
    return {
        tasks: tasks.filter(pending), habits: habits.filter(pending), reminders: reminders.filter(pending),
        upcoming, recurring, done, total: tasks.length + habits.length + reminders.length,
    };
}
