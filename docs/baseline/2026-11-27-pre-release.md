# VectorGuard baseline snapshot 2026-11-27T07:23:09Z (before release)
## /metrics counters (since last API restart)
vectorguard_join_requests_total{result="declined"} 329.0
vectorguard_join_requests_total{result="pending"} 311.0
vectorguard_join_requests_total{result="approved"} 49.0
vectorguard_join_requests_total{result="timeout"} 246.0
vectorguard_verify_total{result="success"} 49.0
vectorguard_verify_total{result="wrong_answer"} 5.0
vectorguard_verify_total{result="not_found"} 2.0
vectorguard_kicks_total 246.0
## DB
join_requests by status: [('approved', 878), ('timeout', 1504)]
join_requests last 30d by status: [('approved', 147), ('timeout', 416)]
per group (30d) approved/timeout: [(-1004478930151, 1, 2), (-1001914880235, 4, 26), (-1001269945539, 35, 267), (-1001189280641, 107, 121)]
mod_logs by action: [('warn', 388), ('ad_selfdel', 146), ('autowarn', 71), ('ad_undo', 7), ('ban', 6), ('ad_dismissed', 4), ('ad_del', 3), ('unmute', 1), ('unban', 1), ('mute', 1)]
