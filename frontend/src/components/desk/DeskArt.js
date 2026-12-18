import React from 'react';
import skyline from './skyline.svg';

export function Icon({ name }) {
    return <svg className="icon" aria-hidden="true"><use href={'#desk-' + name} /></svg>;
}

export function DeskHeader({ date, add, manage }) {
    return <header className="hero">
        <svg aria-hidden="true" style={{ display: 'none' }}>
            <symbol id="desk-plus" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></symbol>
            <symbol id="desk-minus" viewBox="0 0 24 24"><path d="M5 12h14"/></symbol>
            <symbol id="desk-chevron" viewBox="0 0 24 24"><path d="m9 5 7 7-7 7"/></symbol>
            <symbol id="desk-tune" viewBox="0 0 24 24"><path d="M3 7h3m6 0h9M3 17h9m6 0h3"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/></symbol>
            <symbol id="desk-x" viewBox="0 0 24 24"><path d="m6 6 12 12M6 18 18 6"/></symbol>
            <symbol id="desk-drop" viewBox="0 0 24 24"><path d="M12 2C10 6 5 10 5 15a7 7 0 1 0 14 0c0-5-5-9-7-13Z"/><path d="M9 15a3 3 0 0 0 3 3"/></symbol>
            <symbol id="desk-tick" viewBox="0 0 24 24"><path d="m5 12 5 5L20 6"/></symbol>
            <symbol id="desk-out" viewBox="0 0 24 24"><path d="M10 5H5v14h14v-5M13 3h8v8m-1-7L10 14"/></symbol>
            <symbol id="desk-leaf" viewBox="0 0 24 24"><path d="M12 21v-7M4 5c6 0 8 4 8 9-5 0-8-3-8-9ZM21 3c-7 0-9 4-9 9 6 0 9-4 9-9Z"/></symbol>
        </svg>
        <img className="skyline" alt="" src={skyline} />
        <div className="bar">
            <div className="brand">
              <svg aria-hidden="true" viewBox="0 0 40 40" fill="none" stroke="#ffcf67">
                <circle cx="20" cy="20" r="16" stroke="#596079" strokeWidth="5" strokeDasharray="7.2 1.18"/>
                <path d="M20 4a16 16 0 1 1-16 16" strokeWidth="5" strokeDasharray="7.2 1.18"/>
                <path d="m15 22 5-5 5 5" strokeWidth="3"/>
              </svg>
              <span>ME <b>v2</b></span>
            </div>
            <div className="quick">
                <button className="tool" id="quickAdd" onClick={add}><Icon name="plus" />Add task</button>
                <button id="settings" aria-label="Manage reminders and tasks" onClick={manage}><Icon name="tune" /></button>
            </div>
        </div>
        <div className="intro"><h1>Today</h1><p id="date">
            {new Date(date + 'T12:00').toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' })}
        </p></div>
    </header>;
}
