# Dream: self-improvement

Read by the conductor when a phase reports friction, a failing script or a critical finding. A subagent does not call `observe.py`: it reports the observation in its summary (`OBSERVE: <where> | <what> | <fix>`) and the conductor logs it.

A critical finding is not only reported, it is analysed into a proposed fix. Where one reveals a defect in the system itself, draft the change and queue it for sign-off at the sweep. It is not integrated automatically, because a wrong self-edit would propagate silently through every later run. What is autonomous is the detection and the proposal, never the edit.

**The trigger is not only a critical finding.** A defect can be small and still real: a stale path in a deployed file, a mechanical step done by hand for want of a script, a check that flags what it should not, a bookkeeping id that collides. These surface while the work is being done rather than as a phase's pass or fail, so without a home they get routed around in the moment and then persist run after run. Any friction noticed in any operation is recorded to the standing system-observations list, kept distinct from the content queue, each with what, where, and a proposed fix, through `observe.py <vault> add --where --what --fix`, which the next queue generation merges in. **The bar to record is deliberately low; the bar to change is unchanged.**

**Record it in that list and nowhere else.** An idea mentioned only in a run-log entry has not been proposed, it has been buried, because the decision is taken by walking the list. Lift it into the list in the same run rather than leaving it where it surfaced.

**A failing script is recorded in the run where it fails.** When a plugin script ends in a traceback during any run, record it with `observe.py` in that same run: the script and line as `--where`, the error as `--what`, and a proposed fix with its diff when it is small as `--fix`; then work around it if a way exists and say so in the report. In Code a hook (`bug_signal.py`) says this the moment the script fails, and the runner appends it to a failed run on other surfaces.

Fix at the cause rather than the symptom, per `rules/cognition.md §6. Fixing: the symptom is not the fault`: ask why the existing rule did not hold and what else shares that cause, and prefer a check to a restatement.
