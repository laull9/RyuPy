"""按地区聚合账单并渲染有 HTML 转义的 UTF-8 报表。"""
import duckdb
import jinja2


def render(database):
    connection = duckdb.connect(database, read_only=True)
    try:
        rows = connection.execute(
            'SELECT region, SUM(amount) FROM sales GROUP BY region ORDER BY region'
        ).fetchall()
    finally:
        connection.close()
    template = jinja2.Environment(autoescape=True).from_string(
        '<table>{% for region, total in rows %}'
        '<tr><td>{{ region }}</td><td>{{ total }}</td></tr>'
        '{% endfor %}</table>'
    )
    return template.render(rows=rows)
