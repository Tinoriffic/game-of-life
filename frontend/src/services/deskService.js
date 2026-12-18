import api from '../axios';

export const deskService = {
    async read() {
        return (await api.get('/desk')).data;
    },
    async save(day, row, item) {
        const response = row
            ? await api.patch('/desk/' + row.id, { day, revision: row.revision, item })
            : await api.post('/desk', { day, item });
        return response.data;
    },
    async progress(day, row, count) {
        return (await api.patch('/desk/' + row.id, { day, revision: row.revision, count })).data;
    },
    async remove(day, row) {
        await api.delete('/desk/' + row.id, { params: { day, revision: row.revision } });
        return { id: row.id, removed: true };
    },
};

// Only broadcast invalidation. Each window reads fresh data with its own session.
export function notifyChange(scope = 'habits') {
    try { localStorage.setItem('mev2:' + scope, String(Date.now())); } catch {}
}

export function watchChanges(refresh, includeDesk = false) {
    const changed = ({ key, newValue }) => {
        if (key === 'accessToken' && !newValue) {
            window.location.replace('/login');
            return;
        }
        if (key === 'mev2:habits' || (includeDesk && key === 'mev2:desk')) refresh();
    };
    window.addEventListener('storage', changed);
    return () => window.removeEventListener('storage', changed);
}
