/**
 * ShopPilot — Inventory Controller
 * Advanced combinable filtering, search, sorting, table/grid views,
 * product detail modal with sparklines, and full manual CRUD operations.
 */

let inventoryState = {
  products: [],
  filteredProducts: [],
  activeCategories: new Set(['all']),
  search: '',
  minPrice: null,
  maxPrice: null,
  stockRange: 'all',
  stockStatus: 'all',
  demandTrend: 'all',
  performance: 'all',
  sortBy: 'name',
  sortOrder: 'asc',
  view: 'table',
  currentModalProduct: null
};

let productSparklineChart = null;
let searchDebounceTimer = null;
let selectedCSVFile = null;

// ============================================================================
// DATA FETCHING & FILTERING
// ============================================================================

async function loadInventoryData() {
  try {
    const params = new URLSearchParams();

    if (inventoryState.search) {
      params.append('search', inventoryState.search);
    }

    if (!inventoryState.activeCategories.has('all')) {
      inventoryState.activeCategories.forEach(c => params.append('category', c));
    }

    if (inventoryState.minPrice !== null && !isNaN(inventoryState.minPrice)) {
      params.append('min_price', inventoryState.minPrice);
    }
    if (inventoryState.maxPrice !== null && !isNaN(inventoryState.maxPrice)) {
      params.append('max_price', inventoryState.maxPrice);
    }

    // Stock range mapping
    if (inventoryState.stockRange !== 'all') {
      if (inventoryState.stockRange === '0-10') {
        params.append('stock_min', 0);
        params.append('stock_max', 10);
      } else if (inventoryState.stockRange === '10-50') {
        params.append('stock_min', 10);
        params.append('stock_max', 50);
      } else if (inventoryState.stockRange === '50-100') {
        params.append('stock_min', 50);
        params.append('stock_max', 100);
      } else if (inventoryState.stockRange === '100+') {
        params.append('stock_min', 100);
      }
    }

    if (inventoryState.stockStatus !== 'all') {
      params.append('stock_status', inventoryState.stockStatus);
    }
    if (inventoryState.demandTrend !== 'all') {
      params.append('demand_trend', inventoryState.demandTrend);
    }
    if (inventoryState.performance !== 'all') {
      params.append('performance', inventoryState.performance);
    }

    params.append('sort_by', inventoryState.sortBy);
    params.append('sort_order', inventoryState.sortOrder);

    const res = await fetch(`/api/inventory?${params.toString()}`);
    if (res.ok) {
      const data = await res.json();
      inventoryState.filteredProducts = data.products;
      renderCategoryChips(data.available_categories);
      renderInventoryUI(data);
      renderActiveFilterChips();
    }
  } catch (err) {
    console.error('Error fetching inventory:', err);
    showToast('Failed to load inventory data.', 'error');
  }
}

// ============================================================================
// UI RENDERING
// ============================================================================

function renderInventoryUI(data) {
  const countText = document.getElementById('inventoryCountText');
  const countBadge = document.getElementById('filteredCountBadge');
  if (countText) {
    countText.textContent = `Showing ${data.filtered_count} of ${data.total_count} products`;
  }
  if (countBadge) {
    countBadge.textContent = data.filtered_count;
  }

  const emptyState = document.getElementById('inventoryEmptyState');
  const tableWrapper = document.getElementById('inventoryTableWrapper');
  const gridWrapper = document.getElementById('inventoryGridWrapper');

  if (data.filtered_count === 0) {
    if (emptyState) emptyState.style.display = 'block';
    if (tableWrapper) tableWrapper.style.display = 'none';
    if (gridWrapper) gridWrapper.style.display = 'none';
    return;
  }

  if (emptyState) emptyState.style.display = 'none';

  if (inventoryState.view === 'table') {
    if (tableWrapper) tableWrapper.style.display = 'block';
    if (gridWrapper) gridWrapper.style.display = 'none';
    renderTableView(data.products);
  } else {
    if (tableWrapper) tableWrapper.style.display = 'none';
    if (gridWrapper) gridWrapper.style.display = 'grid';
    renderGridView(data.products);
  }
}

function renderTableView(products) {
  const tbody = document.getElementById('inventoryTableBody');
  if (!tbody) return;

  tbody.innerHTML = products.map(p => `
    <tr>
      <td>
        <div class="prod-name-cell" onclick="openProductModalById(${escapeHTML(JSON.stringify(p.product_id))})">${escapeHTML(p.name)}</div>
        <div class="prod-sub-cell">${escapeHTML(p.product_id)} • ${escapeHTML(p.supplier)}</div>
      </td>
      <td><span class="badge badge-slate">${escapeHTML(p.category)}</span></td>
      <td><strong>₹${p.price.toFixed(2)}</strong></td>
      <td>
        <strong>${p.stock}</strong>
        <span class="prod-sub-cell" style="display: block;">Reorder: ${p.reorder_level}</span>
      </td>
      <td>${p.stock_coverage_days >= 999 ? '∞' : p.stock_coverage_days + 'd'}</td>
      <td>${p.units_sold}</td>
      <td>₹${p.revenue.toLocaleString('en-IN')}</td>
      <td><span class="badge ${getDemandBadgeClass(p.demand_trend)}">${escapeHTML(p.demand_trend)}</span></td>
      <td><span class="badge ${getStatusBadgeClass(p.stock_status)}">${escapeHTML(p.stock_status)}</span></td>
      <td class="text-right">
        <div class="table-actions">
          <button class="btn btn-secondary btn-sm" onclick="openProductModalById(${escapeHTML(JSON.stringify(p.product_id))})" title="View details">Details</button>
          <button class="btn btn-secondary btn-sm" onclick="openAdjustStockModal(${escapeHTML(JSON.stringify(p.product_id))}, ${escapeHTML(JSON.stringify(p.name))}, ${p.stock})" title="Update stock">Stock</button>
          <button class="btn btn-secondary btn-sm" onclick="openChangePriceModal(${escapeHTML(JSON.stringify(p.product_id))}, ${escapeHTML(JSON.stringify(p.name))}, ${p.price})" title="Change price">Price</button>
        </div>
      </td>
    </tr>
  `).join('');
}

function renderGridView(products) {
  const container = document.getElementById('inventoryGridWrapper');
  if (!container) return;

  container.innerHTML = products.map(p => `
    <div class="product-card">
      <div class="card-top">
        <div>
          <div class="card-product-name" onclick="openProductModalById(${escapeHTML(JSON.stringify(p.product_id))})">${escapeHTML(p.name)}</div>
          <div class="card-product-id">${escapeHTML(p.product_id)} • ${escapeHTML(p.category)}</div>
        </div>
        <span class="badge ${getStatusBadgeClass(p.stock_status)}">${escapeHTML(p.stock_status)}</span>
      </div>

      <div class="card-price-row">
        <div class="card-price">₹${p.price.toFixed(2)}</div>
        <span class="badge ${getDemandBadgeClass(p.demand_trend)}">${escapeHTML(p.demand_trend)} Demand</span>
      </div>

      <div class="card-metrics-grid">
        <div class="card-metric-item">Stock: <strong>${p.stock} units</strong></div>
        <div class="card-metric-item">Coverage: <strong>${p.stock_coverage_days >= 999 ? '∞' : p.stock_coverage_days + 'd'}</strong></div>
        <div class="card-metric-item">Units Sold: <strong>${p.units_sold}</strong></div>
        <div class="card-metric-item">Revenue: <strong>₹${p.revenue.toLocaleString('en-IN')}</strong></div>
      </div>

      <div class="card-footer">
        <button class="btn btn-secondary btn-sm" style="flex: 1;" onclick="openProductModalById(${escapeHTML(JSON.stringify(p.product_id))})">View Details</button>
        <button class="btn btn-secondary btn-sm" onclick="openAdjustStockModal(${escapeHTML(JSON.stringify(p.product_id))}, ${escapeHTML(JSON.stringify(p.name))}, ${p.stock})">Stock</button>
        <button class="btn btn-secondary btn-sm" onclick="openChangePriceModal(${escapeHTML(JSON.stringify(p.product_id))}, ${escapeHTML(JSON.stringify(p.name))}, ${p.price})">Price</button>
      </div>
    </div>
  `).join('');
}

function renderCategoryChips(categories) {
  const container = document.getElementById('categoryChipsContainer');
  const datalist = document.getElementById('categoryDatalist');
  if (!container) return;

  // Datalist for add/edit product modal
  if (datalist && categories) {
    datalist.innerHTML = categories.map(c => `<option value="${escapeHTML(c)}">`).join('');
  }

  const allActive = inventoryState.activeCategories.has('all');
  let html = `<button class="filter-pill ${allActive ? 'active' : ''}" onclick="toggleCategoryFilter('all')">All Categories</button>`;

  (categories || []).forEach(cat => {
    const isActive = inventoryState.activeCategories.has(cat);
    html += `<button class="filter-pill ${isActive ? 'active' : ''}" onclick="toggleCategoryFilter(${escapeHTML(JSON.stringify(cat))})">${escapeHTML(cat)}</button>`;
  });

  container.innerHTML = html;
}

function renderActiveFilterChips() {
  const bar = document.getElementById('activeFiltersBar');
  const list = document.getElementById('activeChipsList');
  if (!bar || !list) return;

  const chips = [];

  // Search chip
  if (inventoryState.search) {
    chips.push({
      label: `Search: "${inventoryState.search}"`,
      onRemove: 'clearSearch()'
    });
  }

  // Category chips
  if (!inventoryState.activeCategories.has('all')) {
    inventoryState.activeCategories.forEach(cat => {
      chips.push({
        label: `Category: ${cat}`,
        onRemove: `toggleCategoryFilter('${cat}')`
      });
    });
  }

  // Price range
  if (inventoryState.minPrice !== null || inventoryState.maxPrice !== null) {
    const minStr = inventoryState.minPrice !== null ? `₹${inventoryState.minPrice}` : '₹0';
    const maxStr = inventoryState.maxPrice !== null ? `₹${inventoryState.maxPrice}` : '∞';
    chips.push({
      label: `Price: ${minStr} – ${maxStr}`,
      onRemove: 'clearPriceRange()'
    });
  }

  // Stock range
  if (inventoryState.stockRange !== 'all') {
    chips.push({
      label: `Stock: ${inventoryState.stockRange} units`,
      onRemove: `resetSelectFilter('stockRangeSelect', 'all')`
    });
  }

  // Stock status
  if (inventoryState.stockStatus !== 'all') {
    chips.push({
      label: `Status: ${inventoryState.stockStatus}`,
      onRemove: `resetSelectFilter('stockStatusSelect', 'all')`
    });
  }

  // Demand
  if (inventoryState.demandTrend !== 'all') {
    chips.push({
      label: `Demand: ${inventoryState.demandTrend}`,
      onRemove: `resetSelectFilter('demandTrendSelect', 'all')`
    });
  }

  // Performance
  if (inventoryState.performance !== 'all') {
    chips.push({
      label: `Performance: ${inventoryState.performance}`,
      onRemove: `resetSelectFilter('performanceSelect', 'all')`
    });
  }

  if (chips.length > 0) {
    bar.style.display = 'flex';
    list.innerHTML = chips.map(c => `
      <div class="active-filter-chip">
        <span>${escapeHTML(c.label)}</span>
        <span class="chip-remove-x" onclick="${c.onRemove}">✕</span>
      </div>
    `).join('');
  } else {
    bar.style.display = 'none';
    list.innerHTML = '';
  }
}

// ============================================================================
// FILTER HANDLERS
// ============================================================================

function handleSearchInput() {
  const input = document.getElementById('inventorySearchInput');
  const clearBtn = document.getElementById('searchClearBtn');
  const val = input.value;

  if (clearBtn) {
    clearBtn.style.display = val.length > 0 ? 'block' : 'none';
  }

  clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    inventoryState.search = val.trim();
    loadInventoryData();
  }, 250);
}

function clearSearch() {
  const input = document.getElementById('inventorySearchInput');
  const clearBtn = document.getElementById('searchClearBtn');
  if (input) input.value = '';
  if (clearBtn) clearBtn.style.display = 'none';
  inventoryState.search = '';
  loadInventoryData();
}

function toggleCategoryFilter(cat) {
  if (cat === 'all') {
    inventoryState.activeCategories = new Set(['all']);
  } else {
    inventoryState.activeCategories.delete('all');
    if (inventoryState.activeCategories.has(cat)) {
      inventoryState.activeCategories.delete(cat);
      if (inventoryState.activeCategories.size === 0) {
        inventoryState.activeCategories.add('all');
      }
    } else {
      inventoryState.activeCategories.add(cat);
    }
  }
  loadInventoryData();
}

function setPriceRange(min, max) {
  const minInput = document.getElementById('minPriceInput');
  const maxInput = document.getElementById('maxPriceInput');
  if (minInput) minInput.value = min;
  if (maxInput) maxInput.value = max;
  inventoryState.minPrice = min;
  inventoryState.maxPrice = max;
  loadInventoryData();
}

function clearPriceRange() {
  const minInput = document.getElementById('minPriceInput');
  const maxInput = document.getElementById('maxPriceInput');
  if (minInput) minInput.value = '';
  if (maxInput) maxInput.value = '';
  inventoryState.minPrice = null;
  inventoryState.maxPrice = null;
  loadInventoryData();
}

function handleFilterChange() {
  const sortSelect = document.getElementById('sortBySelect');
  if (sortSelect) {
    const [field, order] = sortSelect.value.split(':');
    inventoryState.sortBy = field;
    inventoryState.sortOrder = order;
  }

  const minInput = document.getElementById('minPriceInput');
  const maxInput = document.getElementById('maxPriceInput');
  inventoryState.minPrice = minInput && minInput.value ? parseFloat(minInput.value) : null;
  inventoryState.maxPrice = maxInput && maxInput.value ? parseFloat(maxInput.value) : null;

  const stockRangeSelect = document.getElementById('stockRangeSelect');
  if (stockRangeSelect) inventoryState.stockRange = stockRangeSelect.value;

  const stockStatusSelect = document.getElementById('stockStatusSelect');
  if (stockStatusSelect) inventoryState.stockStatus = stockStatusSelect.value;

  const demandTrendSelect = document.getElementById('demandTrendSelect');
  if (demandTrendSelect) inventoryState.demandTrend = demandTrendSelect.value;

  const performanceSelect = document.getElementById('performanceSelect');
  if (performanceSelect) inventoryState.performance = performanceSelect.value;

  loadInventoryData();
}

function resetSelectFilter(selectId, defaultVal = 'all') {
  const sel = document.getElementById(selectId);
  if (sel) {
    sel.value = defaultVal;
    handleFilterChange();
  }
}

function clearAllFilters() {
  inventoryState.search = '';
  inventoryState.activeCategories = new Set(['all']);
  inventoryState.minPrice = null;
  inventoryState.maxPrice = null;
  inventoryState.stockRange = 'all';
  inventoryState.stockStatus = 'all';
  inventoryState.demandTrend = 'all';
  inventoryState.performance = 'all';
  inventoryState.sortBy = 'name';
  inventoryState.sortOrder = 'asc';

  const sInput = document.getElementById('inventorySearchInput');
  if (sInput) sInput.value = '';
  const clearBtn = document.getElementById('searchClearBtn');
  if (clearBtn) clearBtn.style.display = 'none';

  clearPriceRange();

  const selects = ['stockRangeSelect', 'stockStatusSelect', 'demandTrendSelect', 'performanceSelect'];
  selects.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = 'all';
  });

  const sortSelect = document.getElementById('sortBySelect');
  if (sortSelect) sortSelect.value = 'name:asc';

  loadInventoryData();
}

function switchInventoryView(mode) {
  inventoryState.view = mode;
  document.getElementById('viewTableBtn').classList.toggle('active', mode === 'table');
  document.getElementById('viewGridBtn').classList.toggle('active', mode === 'grid');
  loadInventoryData();
}

// ============================================================================
// PRODUCT DETAIL MODAL & SPARKLINE
// ============================================================================

async function openProductModalById(productId) {
  try {
    const res = await fetch(`/api/inventory/${encodeURIComponent(productId)}`);
    if (!res.ok) {
      showToast('Product not found.', 'error');
      return;
    }
    const product = await res.json();
    inventoryState.currentModalProduct = product;

    document.getElementById('modalProdName').textContent = product.name;
    document.getElementById('modalProdId').textContent = `${product.product_id} • Added: ${product.date_added || 'N/A'}`;
    document.getElementById('modalProdAiInsight').textContent = product.ai_insight || 'Demand and stock velocity within expected ranges.';

    document.getElementById('modalProdPrice').textContent = `₹${product.price.toFixed(2)}`;
    document.getElementById('modalProdCost').textContent = `₹${product.cost.toFixed(2)}`;
    document.getElementById('modalProdStock').textContent = `${product.stock} units`;
    document.getElementById('modalProdCoverage').textContent = product.stock_coverage_days >= 999 ? '∞' : `${product.stock_coverage_days} days`;

    document.getElementById('modalProdCategory').textContent = product.category;
    document.getElementById('modalProdSupplier').textContent = product.supplier;
    document.getElementById('modalProdReorder').textContent = `${product.reorder_level} units`;
    document.getElementById('modalProdDailySales').textContent = `${product.avg_daily_sales} units/day`;
    document.getElementById('modalProdSold').textContent = `${product.units_sold} units`;
    document.getElementById('modalProdRevenue').textContent = `₹${product.revenue.toLocaleString('en-IN')}`;
    document.getElementById('modalProdProfit').textContent = `₹${product.profit.toLocaleString('en-IN')}`;
    document.getElementById('modalProdMargin').textContent = `${product.profit_margin.toFixed(1)}%`;

    renderProductSparkline(product.recent_sales_history || []);

    document.getElementById('productDetailModal').style.display = 'flex';
  } catch (err) {
    console.error('Error fetching product details:', err);
    showToast('Failed to load product details.', 'error');
  }
}

function renderProductSparkline(history) {
  const ctx = document.getElementById('productSalesTrendChart');
  if (!ctx || typeof Chart === 'undefined') return;

  if (productSparklineChart) {
    productSparklineChart.destroy();
  }

  const labels = history.map(h => h.date ? h.date.split('-').slice(1).join('/') : '');
  const units = history.map(h => h.units);

  productSparklineChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: labels,
      datasets: [{
        label: 'Units Sold',
        data: units,
        backgroundColor: 'rgba(99, 102, 241, 0.7)',
        borderRadius: 4
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false }
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: '#64748B', font: { size: 10 } } },
        y: { grid: { color: 'rgba(255, 255, 255, 0.04)' }, ticks: { color: '#64748B', precision: 0 } }
      }
    }
  });
}

function closeProductModal() {
  document.getElementById('productDetailModal').style.display = 'none';
}

// ============================================================================
// MANUAL CRUD MODALS & OPERATIONS
// ============================================================================

function openAddProductModal() {
  document.getElementById('addEditModalTitle').textContent = 'Add New Product';
  document.getElementById('formProductId').value = '';
  document.getElementById('formProductName').value = '';
  document.getElementById('formProductDescription').value = '';
  document.getElementById('formProductCategory').value = '';
  document.getElementById('formProductSupplier').value = '';
  document.getElementById('formProductPrice').value = '';
  document.getElementById('formProductCost').value = '';
  document.getElementById('formProductStock').value = '';
  document.getElementById('formProductReorder').value = '15';
  document.getElementById('addEditProductModal').style.display = 'flex';
}

function openEditProductModalCurrent() {
  const p = inventoryState.currentModalProduct;
  if (!p) return;
  closeProductModal();

  document.getElementById('addEditModalTitle').textContent = `Edit: ${p.name}`;
  document.getElementById('formProductId').value = p.product_id;
  document.getElementById('formProductName').value = p.name;
  document.getElementById('formProductDescription').value = p.description || '';
  document.getElementById('formProductCategory').value = p.category;
  document.getElementById('formProductSupplier').value = p.supplier;
  document.getElementById('formProductPrice').value = p.price;
  document.getElementById('formProductCost').value = p.cost;
  document.getElementById('formProductStock').value = p.stock;
  document.getElementById('formProductReorder').value = p.reorder_level;
  document.getElementById('addEditProductModal').style.display = 'flex';
}

function closeAddEditModal() {
  document.getElementById('addEditProductModal').style.display = 'none';
}

async function handleProductFormSubmit(e) {
  e.preventDefault();
  const prodId = document.getElementById('formProductId').value;
  const isEdit = !!prodId;

  const payload = {
    name: document.getElementById('formProductName').value.trim(),
    description: document.getElementById('formProductDescription').value.trim(),
    category: document.getElementById('formProductCategory').value.trim(),
    supplier: document.getElementById('formProductSupplier').value.trim(),
    price: parseFloat(document.getElementById('formProductPrice').value),
    cost: parseFloat(document.getElementById('formProductCost').value),
    stock: parseInt(document.getElementById('formProductStock').value),
    reorder_level: parseInt(document.getElementById('formProductReorder').value)
  };

  try {
    const url = isEdit ? `/api/inventory/${encodeURIComponent(prodId)}` : '/api/inventory';
    const method = isEdit ? 'PUT' : 'POST';

    const res = await fetch(url, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      showToast(isEdit ? 'Product updated successfully.' : 'Product added successfully.', 'success');
      closeAddEditModal();
      loadInventoryData();
      loadDashboardData();
      loadSystemStatus();
    } else {
      const err = await res.json();
      showToast(err.detail || 'Failed to save product.', 'error');
    }
  } catch (err) {
    showToast('Error saving product.', 'error');
  }
}

// Adjust Stock Modal
function openAdjustStockModal(prodId, name, stock) {
  document.getElementById('stockAdjustProdId').value = prodId;
  document.getElementById('stockAdjustProdName').textContent = `${name} (${prodId}) — Current: ${stock} units`;
  document.getElementById('stockDeltaInput').value = '';
  document.getElementById('stockSetInput').value = '';
  document.getElementById('adjustStockModal').style.display = 'flex';
}

function openAdjustStockModalCurrent() {
  const p = inventoryState.currentModalProduct;
  if (!p) return;
  openAdjustStockModal(p.product_id, p.name, p.stock);
}

function closeAdjustStockModal() {
  document.getElementById('adjustStockModal').style.display = 'none';
}

function toggleStockMode() {
  const mode = document.querySelector('input[name="stockAdjustMode"]:checked').value;
  document.getElementById('stockDeltaGroup').style.display = mode === 'delta' ? 'block' : 'none';
  document.getElementById('stockSetGroup').style.display = mode === 'set' ? 'block' : 'none';
}

async function handleAdjustStockSubmit(e) {
  e.preventDefault();
  const prodId = document.getElementById('stockAdjustProdId').value;
  const mode = document.querySelector('input[name="stockAdjustMode"]:checked').value;
  
  const payload = {};
  if (mode === 'delta') {
    const deltaVal = document.getElementById('stockDeltaInput').value;
    if (!deltaVal) {
      showToast('Please enter units to add or subtract.', 'error');
      return;
    }
    payload.delta = parseInt(deltaVal);
  } else {
    const setVal = document.getElementById('stockSetInput').value;
    if (!setVal) {
      showToast('Please enter absolute stock quantity.', 'error');
      return;
    }
    payload.set_to = parseInt(setVal);
  }

  try {
    const res = await fetch(`/api/inventory/${encodeURIComponent(prodId)}/stock`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (res.ok) {
      const updated = await res.json();
      showToast(`Stock updated to ${updated.stock} units.`, 'success');
      closeAdjustStockModal();
      closeProductModal();
      loadInventoryData();
      loadDashboardData();
    } else {
      showToast('Failed to adjust stock.', 'error');
    }
  } catch (err) {
    showToast('Network error updating stock.', 'error');
  }
}

// Change Price Modal
function openChangePriceModal(prodId, name, price) {
  document.getElementById('priceAdjustProdId').value = prodId;
  document.getElementById('priceAdjustProdName').textContent = `${name} (${prodId}) — Current: ₹${price.toFixed(2)}`;
  document.getElementById('newPriceInput').value = price;
  document.getElementById('changePriceModal').style.display = 'flex';
}

function openChangePriceModalCurrent() {
  const p = inventoryState.currentModalProduct;
  if (!p) return;
  openChangePriceModal(p.product_id, p.name, p.price);
}

function closeChangePriceModal() {
  document.getElementById('changePriceModal').style.display = 'none';
}

async function handleChangePriceSubmit(e) {
  e.preventDefault();
  const prodId = document.getElementById('priceAdjustProdId').value;
  const newPrice = parseFloat(document.getElementById('newPriceInput').value);

  try {
    const res = await fetch(`/api/inventory/${encodeURIComponent(prodId)}/price`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_price: newPrice })
    });

    if (res.ok) {
      showToast(`Price updated to ₹${newPrice.toFixed(2)}.`, 'success');
      closeChangePriceModal();
      closeProductModal();
      loadInventoryData();
      loadDashboardData();
    } else {
      showToast('Failed to update price.', 'error');
    }
  } catch (err) {
    showToast('Network error updating price.', 'error');
  }
}

// Delete Confirmation
function promptDeleteProductCurrent() {
  const p = inventoryState.currentModalProduct;
  if (!p) return;
  
  openConfirmationDialog(
    `Are you sure you want to permanently delete <strong>${escapeHTML(p.name)}</strong> (${escapeHTML(p.product_id)})? This will remove all associated catalog data.`,
    async () => {
      try {
        const res = await fetch(`/api/inventory/${encodeURIComponent(p.product_id)}`, { method: 'DELETE' });
        if (res.ok) {
          showToast(`Deleted ${p.name}.`, 'success');
          closeConfirmationModal();
          closeProductModal();
          loadInventoryData();
          loadDashboardData();
          loadSystemStatus();
        } else {
          showToast('Failed to delete product.', 'error');
        }
      } catch (err) {
        showToast('Network error deleting product.', 'error');
      }
    }
  );
}

function openConfirmationDialog(htmlMessage, onConfirm) {
  const msgEl = document.getElementById('confirmationMessageText');
  const btn = document.getElementById('confirmActionExecuteBtn');
  if (msgEl) msgEl.innerHTML = htmlMessage;
  if (btn) {
    btn.onclick = onConfirm;
  }
  document.getElementById('confirmationModal').style.display = 'flex';
}

function closeConfirmationModal() {
  document.getElementById('confirmationModal').style.display = 'none';
}

// ============================================================================
// DEEP-LINK INTO COPILOT WITH FILTERED CONTEXT
// ============================================================================

function askAIAboutFilteredResults() {
  const filteredIds = inventoryState.filteredProducts.map(p => p.product_id);
  if (filteredIds.length === 0) {
    showToast('No products match current filters.', 'error');
    return;
  }

  // Pass filtered context to Copilot controller
  setCopilotFilteredContext(filteredIds, inventoryState.filteredProducts.length);
  switchTab('copilot');

  // Pre-seed query input
  const input = document.getElementById('copilotTextInput');
  if (input) {
    input.value = "Which of these products should I restock first?";
    input.focus();
  }
}

// ============================================================================
// CSV IMPORT PIPELINE
// ============================================================================

function openCSVModal() {
  selectedCSVFile = null;
  document.getElementById('csvFileInput').value = '';
  document.getElementById('selectedCSVFileInfo').style.display = 'none';
  document.getElementById('btnUploadCSVSubmit').disabled = true;
  document.getElementById('csvUploadModal').style.display = 'flex';
}

function closeCSVModal() {
  document.getElementById('csvUploadModal').style.display = 'none';
}

function handleCSVFileSelected(e) {
  const file = e.target.files[0];
  if (!file) return;

  selectedCSVFile = file;
  document.getElementById('selectedCSVFileName').textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
  document.getElementById('selectedCSVFileInfo').style.display = 'block';
  document.getElementById('btnUploadCSVSubmit').disabled = false;
}

async function uploadCSVFile() {
  if (!selectedCSVFile) return;

  const formData = new FormData();
  formData.append('file', selectedCSVFile);

  const btn = document.getElementById('btnUploadCSVSubmit');
  btn.disabled = true;
  btn.textContent = 'Ingesting Data...';

  try {
    const res = await fetch('/api/inventory/upload-csv', {
      method: 'POST',
      body: formData
    });

    if (res.ok) {
      const data = await res.json();
      showToast(data.message, 'success');
      closeCSVModal();
      loadInventoryData();
      loadDashboardData();
      loadSystemStatus();
    } else {
      const err = await res.json();
      showToast(err.detail || 'CSV upload failed.', 'error');
    }
  } catch (err) {
    showToast('Network error during CSV upload.', 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Upload & Ingest';
  }
}
