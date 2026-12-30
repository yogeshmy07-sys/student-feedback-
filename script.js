// Ask before deleting
document.querySelectorAll('form[data-confirm]').forEach(form =>
  form.addEventListener('submit', event => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  }));

// Admin dashboard: load statistics and refresh every 15 seconds
const dashboard = document.getElementById('dashboard');
if (dashboard) {
  const charts = {};
  async function refresh() {
    const response = await fetch(dashboard.dataset.url);
    if (!response.ok) return;
    const data = await response.json();
    ['students', 'teachers', 'feedback', 'average'].forEach(key =>
      document.getElementById(key).textContent = data[key]);
    if (!window.Chart) return;
    for (const [key, type] of [['teacher', 'bar'], ['department', 'doughnut'], ['monthly', 'line']]) {
      const series = data[key];
      if (charts[key]) {
        charts[key].data.labels = series.labels;
        charts[key].data.datasets[0].data = series.values;
        charts[key].update();
        continue;
      }
      const colors = type === 'doughnut' ? ['#1d4ed8', '#60a5fa', '#12275c', '#93c5fd'] : '#1d4ed8';
      charts[key] = new Chart(document.getElementById(key + 'Chart'), {
        type,
        data: { labels: series.labels, datasets: [{ label: key === 'teacher' ? 'Average rating' : 'Responses', data: series.values, backgroundColor: colors, borderColor: colors }] },
        options: { maintainAspectRatio: false, scales: type === 'doughnut' ? {} : { y: { beginAtZero: true, suggestedMax: 5 } } }
      });
    }
  }
  refresh();
  setInterval(refresh, 15000);
}
