/**
 * ShopPilot — Dashboard Controller
 * Connects directly to backend analytical APIs.
 * Renders dynamic KPIs, Chart.js trends, category shares, and automated business alerts.
 */

let salesChartInstance = null;
let categoryChartInstance = null;

async function loadDashboardData() {
  try {
    // 1. Fetch KPIs
    const kpiRes = await fetch('/api/dashboard/statistics');
    if (kpiRes.ok) {
      const kpi = await kpiRes.json();
      renderKPIs(kpi);
    }

    // 2. Fetch Sales Trend
    const salesRes = await fetch('/api/dashboard/sales');
    if (salesRes.ok) {
      const sales = await salesRes.json();
      renderSalesChart(sales);
    }

    // 3. Fetch Category Breakdown
    const catRes = await fetch('/api/dashboard/categories');
    if (catRes.ok) {
      const categories = await catRes.json();
      renderCategoryChart(categories);
    }

    // 4. Fetch Products Performance
    const prodRes = await fetch('/api/dashboard/products');
    if (prodRes.ok) {
      const prods = await prodRes.json();
      renderDashboardTables(prods);
    }

    // 5. Fetch Dynamic Business Alerts
    const alertRes = await fetch('/api/dashboard/alerts');
    if (alertRes.ok) {
      const alerts = await alertRes.json();
      renderAlerts(alerts);
    }
  } catch (err) {
    console.error('Error loading dashboard data:', err);
    showToast('Failed to load live dashboard statistics. Check backend connection.', 'error');
  }
}

function renderKPIs(kpi) {
  document.getElementById('kpiTotalRevenue').textContent = `₹${kpi.total_revenue.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  document.getElementById('kpiTotalOrders').textContent = kpi.total_orders.toLocaleString();
  document.getElementById('kpiTotalProfit').textContent = `₹${kpi.total_profit.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  document.getElementById('kpiAOV').textContent = `₹${kpi.average_order_value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  document.getElementById('kpiInventoryValue').textContent = `₹${kpi.inventory_value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  document.getElementById('kpiTotalProducts').textContent = kpi.total_products;
  document.getElementById('kpiLowStock').textContent = kpi.low_stock_count;
  document.getElementById('kpiOutOfStock').textContent = kpi.out_of_stock_count;

  // Growth badges
  setTrendBadge('kpiRevenueGrowth', kpi.revenue_growth_pct);
  setTrendBadge('kpiOrderGrowth', kpi.order_growth_pct);
  setTrendBadge('kpiProfitGrowth', kpi.profit_growth_pct);
}

function setTrendBadge(elementId, val) {
  const el = document.getElementById(elementId);
  if (!el) return;
  const isPos = val >= 0;
  el.className = `trend-badge ${isPos ? 'positive' : 'negative'}`;
  el.textContent = `${isPos ? '+' : ''}${val.toFixed(1)}%`;
}

function renderSalesChart(points) {
  const ctx = document.getElementById('salesTrendChart');
  if (!ctx || typeof Chart === 'undefined') return;

  const labels = points.map(p => {
    const parts = p.date.split('-');
    return `${parts[1]}/${parts[2]}`;
  });
  const revenues = points.map(p => p.revenue);
  const profits = points.map(p => p.profit);

  if (salesChartInstance) {
    salesChartInstance.destroy();
  }

  salesChartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [
        {
          label: 'Revenue (₹)',
          data: revenues,
          borderColor: '#6366F1',
          backgroundColor: 'rgba(99, 102, 241, 0.1)',
          fill: true,
          tension: 0.35,
          borderWidth: 2,
          pointRadius: 2,
          pointHoverRadius: 6
        },
        {
          label: 'Profit (₹)',
          data: profits,
          borderColor: '#10B981',
          backgroundColor: 'rgba(16, 185, 129, 0.05)',
          fill: true,
          tension: 0.35,
          borderWidth: 2,
          pointRadius: 2,
          pointHoverRadius: 6
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          mode: 'index',
          intersect: false,
          backgroundColor: '#1E293B',
          titleColor: '#F8FAFC',
          bodyColor: '#CBD5E1',
          borderColor: 'rgba(255, 255, 255, 0.1)',
          borderWidth: 1,
          padding: 10,
          callbacks: {
            label: function(context) {
              let label = context.dataset.label || '';
              if (label) label += ': ';
              if (context.parsed.y !== null) {
                label += '₹' + context.parsed.y.toLocaleString('en-IN');
              }
              return label;
            }
          }
        }
      },
      scales: {
        x: {
          grid: { color: 'rgba(255, 255, 255, 0.04)' },
          ticks: { color: '#64748B', font: { size: 11 } }
        },
        y: {
          grid: { color: 'rgba(255, 255, 255, 0.04)' },
          ticks: {
            color: '#64748B',
            font: { size: 11 },
            callback: function(value) {
              return '₹' + (value >= 1000 ? (value / 1000).toFixed(0) + 'k' : value);
            }
          }
        }
      }
    }
  });
}

function renderCategoryChart(categories) {
  const ctx = document.getElementById('categoryShareChart');
  if (!ctx || typeof Chart === 'undefined') return;

  const labels = categories.map(c => c.category);
  const data = categories.map(c => c.revenue);
  const colors = [
    '#6366F1', '#10B981', '#F59E0B', '#EC4899', '#8B5CF6', '#3B82F6', '#14B8A6'
  ];

  if (categoryChartInstance) {
    categoryChartInstance.destroy();
  }

  categoryChartInstance = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: labels,
      datasets: [{
        data: data,
        backgroundColor: colors.slice(0, labels.length),
        borderWidth: 0,
        hoverOffset: 6
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: 'right',
          labels: {
            color: '#94A3B8',
            font: { size: 11 },
            boxWidth: 12,
            padding: 14
          }
        },
        tooltip: {
          backgroundColor: '#1E293B',
          borderColor: 'rgba(255, 255, 255, 0.1)',
          borderWidth: 1,
          callbacks: {
            label: function(context) {
              const val = context.parsed || 0;
              return ` ₹${val.toLocaleString('en-IN')}`;
            }
          }
        }
      },
      cutout: '68%'
    }
  });
}

function renderDashboardTables(data) {
  // Top Selling
  const topBody = document.getElementById('topSellingTableBody');
  if (topBody) {
    topBody.innerHTML = (data.best_sellers || []).map(p => `
      <tr onclick="openProductModalById('${p.product_id}')" style="cursor: pointer;">
        <td>
          <div class="prod-name-cell">${escapeHTML(p.name)}</div>
          <div class="prod-sub-cell">${escapeHTML(p.product_id)}</div>
        </td>
        <td><span class="badge badge-slate">${escapeHTML(p.category)}</span></td>
        <td><strong>${p.units_sold}</strong></td>
        <td>₹${p.revenue.toLocaleString('en-IN')}</td>
        <td><span class="badge ${getStatusBadgeClass(p.stock_status)}">${escapeHTML(p.stock_status)}</span></td>
      </tr>
    `).join('');
  }

  // Underperforming
  const underBody = document.getElementById('underperformingTableBody');
  if (underBody) {
    underBody.innerHTML = (data.worst_performers || []).map(p => `
      <tr onclick="openProductModalById('${p.product_id}')" style="cursor: pointer;">
        <td>
          <div class="prod-name-cell">${escapeHTML(p.name)}</div>
          <div class="prod-sub-cell">${escapeHTML(p.category)}</div>
        </td>
        <td>${p.stock} units</td>
        <td><strong>${p.units_sold}</strong></td>
        <td>${p.stock_coverage_days >= 999 ? '∞' : p.stock_coverage_days + 'd'}</td>
        <td><span class="badge ${getDemandBadgeClass(p.demand_trend)}">${escapeHTML(p.demand_trend)}</span></td>
      </tr>
    `).join('');
  }
}

function renderAlerts(alerts) {
  const badge = document.getElementById('alertBadgeCount');
  if (badge) {
    badge.textContent = alerts.length;
    badge.style.display = alerts.length > 0 ? 'flex' : 'none';
  }

  const drawerBody = document.getElementById('alertsDrawerBody');
  if (drawerBody) {
    if (alerts.length === 0) {
      drawerBody.innerHTML = '<p style="color: #64748B; padding: 20px; text-align: center;">No critical alerts detected.</p>';
      return;
    }

    drawerBody.innerHTML = alerts.map(a => `
      <div class="alert-card ${a.severity}">
        <div class="alert-card-title">${escapeHTML(a.title)}</div>
        <div class="alert-card-desc">${escapeHTML(a.description)}</div>
        <div class="alert-card-time">${escapeHTML(a.created_at)}</div>
      </div>
    `).join('');
  }
}

async function generateDashboardSummary() {
  const banner = document.getElementById('dashboardSummaryBanner');
  const content = document.getElementById('dashboardSummaryContent');
  if (!banner || !content) return;

  banner.style.display = 'block';
  content.innerHTML = `
    <div style="display: flex; align-items: center; gap: 10px; color: #A78BFA;">
      <span class="pulse-dot"></span>
      <span>ShopPilot is compiling your real-time executive business intelligence summary...</span>
    </div>
  `;

  try {
    const res = await fetch('/api/copilot/summary', { method: 'POST' });
    if (res.ok) {
      const data = await res.json();
      content.innerHTML = renderMarkdown(data.explanation);
    } else {
      content.innerHTML = `<p style="color: #F43F5E;">Failed to generate AI business summary.</p>`;
    }
  } catch (err) {
    content.innerHTML = `<p style="color: #F43F5E;">Error connecting to copilot service.</p>`;
  }
}

function closeDashboardSummary() {
  const banner = document.getElementById('dashboardSummaryBanner');
  if (banner) banner.style.display = 'none';
}

function filterByStatus(status) {
  switchTab('inventory');
  const select = document.getElementById('stockStatusSelect');
  if (select) {
    select.value = status;
    handleFilterChange();
  }
}

// Helpers
function getStatusBadgeClass(status) {
  switch (status) {
    case 'Healthy': return 'badge-success';
    case 'Low Stock': return 'badge-warning';
    case 'Critical': return 'badge-danger';
    case 'Out of Stock': return 'badge-danger';
    case 'Overstock': return 'badge-info';
    default: return 'badge-slate';
  }
}

function getDemandBadgeClass(trend) {
  switch (trend) {
    case 'Increasing': return 'badge-success';
    case 'Declining': return 'badge-danger';
    default: return 'badge-slate';
  }
}

function escapeHTML(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function renderMarkdown(md) {
  if (!md) return '';
  let html = escapeHTML(md);
  
  // Bold **text**
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
  
  // Headers
  html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
  html = html.replace(/^## (.*$)/gim, '<h2>$1</h2>');
  html = html.replace(/^# (.*$)/gim, '<h1>$1</h1>');
  
  // Code `code`
  html = html.replace(/`(.*?)`/g, '<code>$1</code>');
  
  // List items
  html = html.replace(/^\- (.*$)/gim, '<li>$1</li>');
  html = html.replace(/(<li>.*<\/li>)/s, '<ul>$1</ul>');
  
  // Paragraphs
  html = html.replace(/\n\n/g, '<br><br>');

  return html;
}
