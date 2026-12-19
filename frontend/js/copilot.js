/**
 * ShopPilot — AI Copilot Controller
 * Handles conversational queries, pre-computed context grounding,
 * structured action cards, confirmation dialogs, and backend execution synchronization.
 */

let copilotState = {
  filteredProductIds: null,
  filteredCount: 0,
  history: [],
  isLoading: false
};

// ============================================================================
// CONTEXT MANAGEMENT
// ============================================================================

function setCopilotFilteredContext(productIds, count) {
  copilotState.filteredProductIds = productIds;
  copilotState.filteredCount = count;

  const banner = document.getElementById('copilotContextBanner');
  const countEl = document.getElementById('contextFilteredCount');
  if (banner && countEl) {
    countEl.textContent = count;
    banner.style.display = 'flex';
  }
}

function clearCopilotFilteredContext() {
  copilotState.history = [];
  copilotState.filteredProductIds = null;
  copilotState.filteredCount = 0;

  const banner = document.getElementById('copilotContextBanner');
  if (banner) banner.style.display = 'none';

  appendChatMessage(
    'ai',
    'Reset context to full store. Ask me any question about your complete inventory and sales performance.'
  );
}

// ============================================================================
// CHAT MESSAGES & DISPATCH
// ============================================================================

function handleChatKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendCopilotMessage();
  }
}

function sendSuggestedPrompt(text) {
  const input = document.getElementById('copilotTextInput');
  if (input) {
    input.value = text;
    sendCopilotMessage();
  }
}

async function sendCopilotMessage() {
  const input = document.getElementById('copilotTextInput');
  const sendBtn = document.getElementById('copilotSendBtn');
  if (!input || copilotState.isLoading) return;

  const query = input.value.trim();
  if (!query) return;

  // Clear input
  input.value = '';
  input.style.height = '48px';

  // Append user bubble
  appendChatMessage('user', query);

  // Show loading indicator
  copilotState.isLoading = true;
  sendBtn.disabled = true;
  const loadingBubbleId = appendLoadingBubble();
  scrollChatToBottom();

  try {
    const payload = {
      query: query,
      history: copilotState.history.slice(-6),
      filtered_product_ids: copilotState.filteredProductIds
    };

    const res = await fetch('/api/copilot/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    removeLoadingBubble(loadingBubbleId);

    if (res.ok) {
      const data = await res.json();
      renderAIResponse(data);
      copilotState.history.push({role: 'user', content: query});
      copilotState.history.push({role: 'assistant', content: data.explanation.slice(0, 10000)});
      copilotState.history = copilotState.history.slice(-6);
    } else {
      const err = await res.json();
      appendChatMessage('ai', `⚠️ Error processing request: ${err.detail || 'Service unavailable.'}`);
    }
  } catch (err) {
    removeLoadingBubble(loadingBubbleId);
    appendChatMessage('ai', '⚠️ Network error communicating with ShopPilot Copilot.');
  } finally {
    copilotState.isLoading = false;
    sendBtn.disabled = false;
    scrollChatToBottom();
  }
}

function appendChatMessage(sender, contentText) {
  const container = document.getElementById('chatMessagesArea');
  if (!container) return;

  const bubble = document.createElement('div');
  bubble.className = `chat-bubble ${sender === 'user' ? 'user-bubble' : 'ai-bubble'}`;

  const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const senderLabel = sender === 'user' ? 'You' : 'ShopPilot Copilot';

  bubble.innerHTML = `
    <div class="bubble-header">
      <span class="bubble-sender">${senderLabel}</span>
      <span class="bubble-time">${now}</span>
    </div>
    <div class="bubble-content">
      ${sender === 'user' ? `<p>${escapeHTML(contentText)}</p>` : renderMarkdown(contentText)}
    </div>
  `;

  container.appendChild(bubble);
  scrollChatToBottom();
}

function appendLoadingBubble() {
  const container = document.getElementById('chatMessagesArea');
  const bubble = document.createElement('div');
  const id = 'loading-' + Date.now();
  bubble.id = id;
  bubble.className = 'chat-bubble ai-bubble';
  bubble.innerHTML = `
    <div class="bubble-content" style="display: flex; align-items: center; gap: 10px; color: #A78BFA;">
      <span class="pulse-dot"></span>
      <span>ShopPilot is analyzing your store data...</span>
    </div>
  `;
  container.appendChild(bubble);
  return id;
}

function removeLoadingBubble(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function scrollChatToBottom() {
  const container = document.getElementById('chatMessagesArea');
  if (container) {
    container.scrollTop = container.scrollHeight;
  }
}

function clearChatHistory() {
  copilotState.history = [];
  const container = document.getElementById('chatMessagesArea');
  if (!container) return;

  container.innerHTML = `
    <div class="chat-bubble ai-bubble">
      <div class="bubble-header">
        <span class="bubble-sender">ShopPilot Copilot</span>
        <span class="bubble-time">Just now</span>
      </div>
      <div class="bubble-content">
        <p>Chat cleared. Ready for your questions or commands!</p>
      </div>
    </div>
  `;
}

// ============================================================================
// STRUCTURED RESPONSE RENDERING & ACTION EXECUTION
// ============================================================================

function renderAIResponse(data) {
  const container = document.getElementById('chatMessagesArea');
  if (!container) return;

  const bubble = document.createElement('div');
  bubble.className = 'chat-bubble ai-bubble';

  const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  let actionCardHtml = '';
  if (data.action_type && data.action_payload) {
    actionCardHtml = buildActionCardHtml(data);
  }

  let followupsHtml = '';
  if (data.suggested_followups && data.suggested_followups.length > 0) {
    followupsHtml = `
      <div style="margin-top: 14px; display: flex; flex-wrap: wrap; gap: 6px;">
        ${data.suggested_followups.map(f => `
          <button class="prompt-chip" onclick="sendSuggestedPrompt(${escapeHTML(JSON.stringify(f))})">${escapeHTML(f)}</button>
        `).join('')}
      </div>
    `;
  }

  bubble.innerHTML = `
    <div class="bubble-header">
      <span class="bubble-sender">ShopPilot Copilot</span>
      <span class="bubble-time">${now}</span>
    </div>
    <div class="bubble-content">
      ${renderMarkdown(data.explanation)}
      ${actionCardHtml}
      ${followupsHtml}
    </div>
  `;

  container.appendChild(bubble);
  scrollChatToBottom();
}

function buildActionCardHtml(data) {
  const p = data.action_payload;
  const isDestructive = !!data.requires_confirmation;
  const actionCardId = 'action-card-' + Date.now();

  let detailsRow = '';
  if (data.action_type === 'add_stock') {
    detailsRow = `
      <tr><td>Target Product:</td><td><strong>${escapeHTML(p.product_name)}</strong> (<code>${p.product_id}</code>)</td></tr>
      <tr><td>Stock Adjustment:</td><td><strong>+${p.delta} units</strong></td></tr>
      <tr><td>Projected Stock:</td><td><strong>${p.new_stock} units</strong></td></tr>
    `;
  } else if (data.action_type === 'set_stock') {
    detailsRow = `
      <tr><td>Target Product:</td><td><strong>${escapeHTML(p.product_name)}</strong> (<code>${p.product_id}</code>)</td></tr>
      <tr><td>New Stock Level:</td><td><strong>${p.set_to} units</strong></td></tr>
    `;
  } else if (data.action_type === 'change_price') {
    detailsRow = `
      <tr><td>Target Product:</td><td><strong>${escapeHTML(p.product_name)}</strong> (<code>${p.product_id}</code>)</td></tr>
      <tr><td>New Selling Price:</td><td><strong>₹${parseFloat(p.new_price).toFixed(2)}</strong></td></tr>
    `;
  } else if (data.action_type === 'delete_product') {
    detailsRow = `
      <tr><td>Target Product:</td><td><strong>${escapeHTML(p.product_name)}</strong> (<code>${p.product_id}</code>)</td></tr>
      <tr><td>Action:</td><td><strong style="color: #F43F5E;">Permanent Deletion</strong></td></tr>
    `;
  } else if (data.action_type === 'batch_delete') {
    detailsRow = `
      <tr><td>Target Scope:</td><td><strong>${p.category ? 'Category: ' + p.category : 'All Inventory'}</strong></td></tr>
      <tr><td>Affected Products:</td><td><strong style="color: #F43F5E;">${p.target_count} products</strong></td></tr>
    `;
  }

  // Store action data in a data attribute
  const jsonPayload = encodeURIComponent(JSON.stringify(data));

  return `
    <div class="ai-action-card ${isDestructive ? 'destructive' : ''}" id="${actionCardId}">
      <div class="action-card-header">
        <span>${isDestructive ? '⚠️ Warning: Destructive Action Proposed' : '⚡ Action Proposal Ready'}</span>
      </div>
      <table class="action-details-table">
        ${detailsRow}
      </table>
      <div class="action-card-buttons">
        <button class="btn btn-sm ${isDestructive ? 'btn-danger' : 'btn-primary'}" onclick="triggerActionExecution('${actionCardId}', '${jsonPayload}')">
          ${isDestructive ? 'Confirm & Execute' : 'Execute Now'}
        </button>
        <button class="btn btn-secondary btn-sm" onclick="cancelActionCard('${actionCardId}')">
          Cancel
        </button>
      </div>
    </div>
  `;
}

async function triggerActionExecution(cardId, encodedData) {
  const data = JSON.parse(decodeURIComponent(encodedData));
  const card = document.getElementById(cardId);

  // If requires confirmation, open safety dialog first
  if (data.requires_confirmation) {
    openConfirmationDialog(
      data.confirmation_message || 'Are you sure you want to execute this destructive operation?',
      async () => {
        closeConfirmationModal();
        await performBackendExecution(cardId, data, true);
      }
    );
    return;
  }

  await performBackendExecution(cardId, data, false);
}

async function performBackendExecution(cardId, data, confirmed) {
  const card = document.getElementById(cardId);
  if (card) {
    card.innerHTML = `
      <div style="display: flex; align-items: center; gap: 8px; color: #A78BFA; font-size: 0.85rem;">
        <span class="pulse-dot"></span>
        <span>Executing operation on backend database...</span>
      </div>
    `;
  }

  try {
    const res = await fetch('/api/copilot/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        action_type: data.action_type,
        action_payload: data.action_payload,
        confirmed: confirmed
      })
    });

    if (res.ok) {
      const result = await res.json();
      if (card) {
        card.className = 'ai-action-card';
        card.style.background = 'rgba(16, 185, 129, 0.1)';
        card.style.borderColor = 'rgba(16, 185, 129, 0.4)';
        card.innerHTML = `
          <div style="color: #10B981; font-weight: 600; font-size: 0.88rem; display: flex; align-items: center; gap: 6px;">
            <span>✓</span> <span>Operation Successfully Completed</span>
          </div>
          <p style="font-size: 0.82rem; color: #CBD5E1; margin-top: 4px;">${escapeHTML(result.message)}</p>
        `;
      }
      showToast(result.message, 'success');

      // Real-time synchronization across UI tabs
      loadInventoryData();
      loadDashboardData();
      loadSystemStatus();
    } else {
      const err = await res.json();
      if (card) {
        card.innerHTML = `<p style="color: #F43F5E; font-size: 0.85rem;">Failed: ${escapeHTML(err.detail || 'Execution error.')}</p>`;
      }
      showToast('Action execution failed.', 'error');
    }
  } catch (err) {
    if (card) {
      card.innerHTML = `<p style="color: #F43F5E; font-size: 0.85rem;">Network error during execution.</p>`;
    }
    showToast('Network error during action execution.', 'error');
  }
}

function cancelActionCard(cardId) {
  const card = document.getElementById(cardId);
  if (card) {
    card.innerHTML = `<span style="font-size: 0.8rem; color: #64748B;">Action cancelled by user.</span>`;
  }
}
