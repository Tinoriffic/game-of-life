import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Native } from '../../native/nativeBridge';
import './DeskLauncher.css';

export default function DeskLauncher() {
    const [menu, setMenu] = useState(false);
    const [panel, setPanel] = useState(null);
    const [blocked, setBlocked] = useState(false);
    const container = useRef(null);

    useEffect(() => {
        if (!panel) return;
        const timer = setInterval(() => { if (panel.closed) setPanel(null); }, 1000);
        return () => clearInterval(timer);
    }, [panel]);

    useEffect(() => {
        if (!menu) return;
        const close = event => { if (!container.current?.contains(event.target)) setMenu(false); };
        document.addEventListener('pointerdown', close);
        return () => document.removeEventListener('pointerdown', close);
    }, [menu]);

    function launch(narrow) {
        setMenu(false);
        const side = Math.min(900, window.screen.availWidth, window.screen.availHeight - 80);
        const width = narrow ? Math.min(380, side) : side;
        const child = window.open('/?desk=1', 'mev2Desk' + (narrow ? 'Narrow' : 'Square'),
            `popup=yes,width=${width},height=${narrow ? Math.min(900, window.screen.availHeight - 80) : side}`);
        setBlocked(!child);
        if (child) {
            setPanel(child);
            child.focus();
        }
    }

    const sameTab = Native.isNative() || window.matchMedia('(pointer: coarse) and (max-width: 767px)').matches;
    return <div className="desk-launcher" ref={container} onKeyDown={e => { if (e.key === 'Escape') setMenu(false); }}>
        {sameTab ? <Link to="/?desk=1">Desk view</Link> : <>
            <button onClick={() => panel && !panel.closed ? panel.focus() : launch(false)}>
                {panel ? 'Show Desk' : 'Desk view'}
            </button>
            <button aria-label="Desk view options" aria-expanded={menu} onClick={() => setMenu(!menu)}>⌄</button>
        </>}
        {(menu || blocked) && <div className="desk-options">
            {blocked && <p role="alert">Your browser blocked the window.</p>}
            {menu && <>
                <button onClick={() => launch(false)}>Square window</button>
                <button onClick={() => launch(true)}>Narrow window</button>
            </>}
            <Link to="/?desk=1">Use this tab</Link>
            {menu && <Link to="/?desk=manage">Manage reminders</Link>}
            {blocked && <button onClick={() => setBlocked(false)}>Dismiss</button>}
        </div>}
    </div>;
}
