{{ config(tags=['quarantine']) }}
{#- Every game a quarantining rule flags, with the rule that flagged it. Same macros as the tests in tests/ (dq_rules.sql). -#}
select game_id, rule_failed, detail, sysdate() as quarantined_at_utc
from (
    {{ rule_final_without_box_score() }}
    union all {{ rule_box_score_sum() }}
    union all {{ rule_implausible_score_or_minutes() }}
    union all {{ rule_domain() }}
    union all {{ rule_relationships() }}
)
