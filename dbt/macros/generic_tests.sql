{% test unique_combination(model, columns) %}
{#- unique over several columns (no dbt_utils in this project) -#}
select {{ columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
