import { useCallback, useEffect, useRef, useState } from 'react';
import { deskService, notifyChange, watchChanges } from '../../services/deskService';
import { habitService } from '../../services/habitService';
import { useForegroundRefresh } from '../../hooks/useForegroundRefresh';

export function useDesk() {
    const [board, setBoard] = useState(null);
    const [offline, setOffline] = useState(false);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);
    const writing = useRef(false);
    const refreshPending = useRef(false);
    const generation = useRef(0);

    const refresh = useCallback(async () => {
        if (writing.current) {
            refreshPending.current = true;
            return;
        }
        refreshPending.current = false;
        const request = ++generation.current;
        try {
            const [today, desk] = await Promise.all([habitService.getToday(), deskService.read()]);
            if (request !== generation.current) return;
            if (today.date !== desk.date) throw new Error('Day changed during refresh');
            setBoard({ today, items: desk.items });
            setOffline(false);
        } catch {
            if (request === generation.current) setOffline(true);
        }
    }, []);

    useForegroundRefresh(refresh);
    useEffect(() => {
        refresh();
        const stop = watchChanges(refresh, true);
        const timer = setInterval(() => { if (!document.hidden) refresh(); }, 60000);
        window.addEventListener('online', refresh);
        const disconnect = () => setOffline(true);
        window.addEventListener('offline', disconnect);
        return () => {
            stop();
            clearInterval(timer);
            window.removeEventListener('online', refresh);
            window.removeEventListener('offline', disconnect);
        };
    }, [refresh]);

    const write = async (operation, scope = 'desk') => {
        if (writing.current) return false;
        writing.current = true;
        generation.current++;
        setBusy(true);
        setError('');
        let reload = true;
        try {
            const saved = await operation();
            if (scope === 'desk') {
                setBoard(current => {
                    const items = current.items.filter(item => item.id !== saved.id);
                    if (!saved.removed) items.push(saved);
                    return { ...current, items: items.sort((a, b) => a.id - b.id) };
                });
                reload = offline;
            }
            notifyChange(scope);
            return true;
        } catch (err) {
            const message = err.response?.data?.detail;
            setError(typeof message === 'string' ? message :
                err.response ? 'Could not save. Check the fields and try again.' : 'Connection lost. Check the latest values before retrying.');
            return false;
        } finally {
            writing.current = false;
            if (reload || refreshPending.current) await refresh();
            setBusy(false);
        }
    };

    return { board, refresh, write, busy, offline, error, clearError: () => setError('') };
}
