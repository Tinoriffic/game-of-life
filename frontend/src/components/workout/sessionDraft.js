export const blankRow = () => ({ weight: '', reps: '', duration: '', done: false });

export const sessionDraft = (days, session) => {
    const day = days.find((d) => d.day_id === session.day_id);
    const exercises = (day?.exercises || []).map((ex) => ({ ...ex }));
    const sets = {};

    session.exercises.forEach((saved, index) => {
        // A program edit can replace the program exercise IDs or remove a lift.
        let exercise = exercises.find((ex) => ex.exercise_id === saved.exercise_id && !sets[ex.program_exercise_id]);
        if (!exercise) {
            exercise = {
                program_exercise_id: `saved-${index}`,
                exercise_id: saved.exercise_id,
                exercise_name: saved.name,
                sets: 0,
            };
            exercises.push(exercise);
        }
        exercise.tracking_type = saved.tracking_type;
        const count = Math.max(exercise.sets, ...saved.sets.map((set) => set.set_number));
        const rows = Array.from({ length: count }, blankRow);
        saved.sets.forEach((set) => {
            rows[set.set_number - 1] = {
                weight: set.weight || '',
                reps: set.reps || '',
                duration: set.duration_seconds || '',
                done: true,
            };
        });
        sets[exercise.program_exercise_id] = rows;
    });

    exercises.forEach((ex) => {
        sets[ex.program_exercise_id] ??= Array.from({ length: ex.sets }, blankRow);
    });
    return { exercises, sets };
};
