{{ config(severity='error', tags=['FR-37']) }}
{#- FR-37 on real data: the 2026 AP poll after the holiday break (published 2026-01-05) must pair with the one before it (2025-12-22),
    14 days earlier, and its ranking_week_start must be that Monday. A calendar that assumed weekly polls would fail this. -#}
select * from {{ ref('dim_ranking_calendar') }}
where season = 2026 and poll_type = 'AP Top 25' and poll_date = '2026-01-05'
  and (prev_poll_date is distinct from '2025-12-22'::date or days_since_prev_poll <> 14 or ranking_week_start <> '2026-01-05'::date)
