# Attribution case analysis

No disagreement is inferred for unexecuted cases. Join attribution_runs.csv by scenario_id; raw_observation and raw_validation identify each evidence chain. Ancestor and initial-load carryover can create B0 associations; timed background activity can appear in B1 windows. These are design expectations, not measured outcomes. All registered cases remain in the table.

- panel: final action; intended trigger openPanel
- ancestor_details: ancestor action; intended trigger openPanel
- ancestor_analysis: ancestor action; intended trigger openPanel
- analysis: final action; intended trigger openAnalysis
- details_negative: negative control; intended trigger None
- initial_only: initial load; intended trigger initial_load
- initial_carried: initial load carried forward; intended trigger initial_load
- portability_final: final action; intended trigger runValidatorCanvas
- benign_graphics: benign graphics; intended trigger openDrawingDemo
- support_negative: negative control; intended trigger None
- equivalent_revisit: repeated equivalent state; intended trigger None
- navigation: navigation load; intended trigger destination_load
- delayed_final: delayed 100 ms; intended trigger trigger
- delayed_ancestor: ancestor delayed 100 ms; intended trigger trigger
- periodic: periodic background; intended trigger timer
- intermittent: intermittent action 0.5 probability; intended trigger trigger
