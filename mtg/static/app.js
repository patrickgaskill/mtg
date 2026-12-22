// MTG card data reports: a single-page app over manifest.json and one JSON file
// per report. Routes live in the URL fragment so GitHub Pages can serve every
// view from index.html: "#/" is the report list, "#/<report>" shows one report,
// and the view is kept after the name so it can be shared: "?field:keyword=0" for
// hidden type-filter toggles, "sort=count:desc,name:asc", and "filters=<JSON>" (an
// AG Grid filter model).

'use strict';

// Card Link Cell Renderer
class CardLinkRenderer {
  constructor() {
    this.tippyInstances = [];
  }

  init(params) {
    this.eGui = document.createElement('span');

    const cardData = params.data;
    const colDef = params.colDef;
    const value = params.value;

    if (!value) {
      this.eGui.textContent = '';
      return;
    }

    // Handle single or multiple cards
    // The supercycle aggregator provides an array of card objects via cardLinkData.
    // Other aggregators provide a single card name string (treated as-is, not split).
    let cardNames;
    const missing = new Set();
    const linkDataField = colDef.cardLinkData;
    if (linkDataField && cardData[linkDataField] && Array.isArray(cardData[linkDataField])) {
      // Extract card names from the structured data (supercycles)
      cardNames = cardData[linkDataField].map(cardObj => cardObj.name);
      // Cards Scryfall doesn't have, such as unreleased supercycle members
      for (const cardObj of cardData[linkDataField]) {
        if (cardObj.missing) missing.add(cardObj.name);
      }
    } else {
      // Single card name - treat as complete name even if it contains commas
      cardNames = [value];
    }

    cardNames.forEach((cardName, index) => {
      if (index > 0) {
        this.eGui.appendChild(document.createTextNode(', '));
      }

      if (missing.has(cardName)) {
        const label = document.createElement('span');
        label.className = 'card-missing';
        label.textContent = `${cardName} (not on Scryfall)`;
        this.eGui.appendChild(label);
        return;
      }

      const link = document.createElement('a');
      link.className = 'card-link';
      link.textContent = cardName;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';

      // Determine the card's Scryfall URI and image
      const cardInfo = this.getCardInfo(cardData, cardName, colDef);

      if (cardInfo.scryfallUri) {
        link.href = cardInfo.scryfallUri;
      } else {
        // Fallback: search by exact card name
        link.href = `https://scryfall.com/search?q=${encodeURIComponent(`!"${cardName}"`)}`;
      }

      // Add tooltip with card image if available
      if (cardInfo.imageUri && typeof tippy !== 'undefined') {
        // Create image element using DOM to prevent XSS
        const img = document.createElement('img');
        img.src = cardInfo.imageUri;
        // Using DOM property assignment (not innerHTML) prevents XSS
        img.alt = `Magic: The Gathering card - ${cardName}`;
        img.className = 'card-tooltip-image';
        img.onerror = function () {
          // Replace broken image with accessible text fallback
          const fallback = document.createElement('span');
          fallback.setAttribute('role', 'img');
          fallback.setAttribute('aria-label', `Card image for ${cardName} unavailable`);
          fallback.textContent = 'Card image unavailable';

          if (this.parentNode) {
            this.parentNode.replaceChild(fallback, this);
          } else {
            console.error('Failed to replace broken card image: no parent node', {
              cardName: cardName,
              imageUri: cardInfo.imageUri
            });
          }
        };

        // Create Tippy instance for this card link.
        // Performance note: Each link gets its own instance, which has memory overhead.
        // This is acceptable because: (1) AG Grid paginates rows, limiting visible instances,
        // (2) destroy() cleans up instances when cells are removed, and (3) the user
        // experience benefit of instant tooltips outweighs using a shared singleton approach.
        const tippyInstance = tippy(link, {
          content: img,
          theme: 'card',
          placement: 'right',
          arrow: false,
          maxWidth: 'none',
          delay: [200, 0],
          trigger: 'mouseenter focus',
          // On touch devices there is no hover: emulated mouseenter on tap
          // would pop the tooltip while also following the link. Disable
          // touch-triggered tooltips so a tap just opens Scryfall.
          touch: false
        });
        this.tippyInstances.push(tippyInstance);
      }

      this.eGui.appendChild(link);
    });
  }

  getCardInfo(cardData, cardName, colDef) {
    // If column has cardLinkData specified, use that field's data
    const linkDataField = colDef.cardLinkData;

    if (linkDataField && cardData[linkDataField]) {
      // Handle array of card objects (e.g., supercycle members)
      if (Array.isArray(cardData[linkDataField])) {
        const cardInfo = cardData[linkDataField].find(c => c.name === cardName);
        if (cardInfo) {
          return {
            scryfallUri: cardInfo.scryfall_uri || null,
            imageUri: cardInfo.image_uri || null
          };
        } else {
          // Log a warning when the expected card is not found in the array
          console.warn(
            '[CardLinkRenderer] Expected card "%s" in array field "%s", but no matching entry was found. Falling back to row-level card data.',
            cardName,
            linkDataField
          );
        }
      } else {
        // Single card object
        const cardInfo = cardData[linkDataField];
        return {
          scryfallUri: cardInfo.scryfall_uri || null,
          imageUri: cardInfo.image_uri || null
        };
      }
    }

    // Fallback: look in row data itself
    return {
      scryfallUri: cardData.scryfall_uri || null,
      imageUri: cardData.image_uri || null
    };
  }

  getGui() {
    return this.eGui;
  }

  refresh(params) {
    // Return false to prevent AG Grid from refreshing this cell renderer in place.
    // Card links are static content that doesn't change based on data updates,
    // so recreating the renderer is more appropriate than refreshing.
    return false;
  }

  destroy() {
    // Clean up Tippy instances to prevent memory leaks
    if (this.tippyInstances) {
      this.tippyInstances.forEach(instance => instance.destroy());
      this.tippyInstances = [];
    }
  }
}

// Suppress AG Grid's cell focus ring on touch devices: tapping a cell draws a
// ring that serves no purpose there. Matches the touch media query in the CSS.
const isTouchDevice = window.matchMedia('(hover: none) and (pointer: coarse)').matches;

const state = {
  manifest: null,
  reportsByName: new Map(),
  dataCache: new Map(),
  gridApi: null,
  currentReport: null,
  typeFilterState: {},
  defaultSort: '',
  viewReady: false, // sorting and filters from the URL have been applied
};

const el = (id) => document.getElementById(id);

function decodeName(name) {
  try {
    return decodeURIComponent(name);
  } catch {
    return name; // malformed escape such as "%"; reported as an unknown report
  }
}

function parseRoute() {
  const hash = window.location.hash.replace(/^#\/?/, '');
  const [name, query = ''] = hash.split('?');
  return { name: decodeName(name), params: new URLSearchParams(query) };
}

function showError(message) {
  const error = el('app-error');
  error.textContent = message;
  error.hidden = !message;
}

function fetchJson(url) {
  return fetch(url).then((response) => {
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    return response.json();
  });
}

// Undo encode_rows in site.py: rebuild row objects and shortened Scryfall links.
const LINK_DECODERS = {
  scryfall_uri: (path) => `https://scryfall.com/card/${path}?utm_source=api`,
  image_uri: (code) => {
    const id = code.slice(1);
    const side = code[0] === 'b' ? 'back' : 'front';
    return `https://cards.scryfall.io/normal/${side}/${id[0]}/${id[1]}/${id}.jpg`;
  },
};

function decodeRows({ fields, rows }) {
  return rows.map((values) => {
    const row = {};
    fields.forEach((field, index) => {
      const value = values[index];
      const decode = LINK_DECODERS[field];
      row[field] = decode && value && !value.startsWith('https:') ? decode(value) : value;
    });
    return row;
  });
}

function loadReportData(report) {
  if (!state.dataCache.has(report.name)) {
    const request = fetchJson(report.dataFile).then(decodeRows).catch((error) => {
      state.dataCache.delete(report.name);
      throw error;
    });
    state.dataCache.set(report.name, request);
  }
  return state.dataCache.get(report.name);
}

function renderReportItem(report) {
  const item = document.createElement('li');
  item.className = 'report-item';
  item.dataset.searchText = `${report.displayName} ${report.description}`.toLowerCase();
  const link = document.createElement('a');
  link.href = `#/${encodeURIComponent(report.name)}`;
  link.textContent = report.displayName;
  const description = document.createElement('p');
  description.className = 'report-description';
  description.textContent = report.description;
  const rows = document.createElement('span');
  rows.className = 'report-rows';
  rows.textContent = ` (${report.rowCount.toLocaleString()} rows)`;
  description.appendChild(rows);
  item.append(link, description);
  return item;
}

// Hide reports that lack any of the typed words, and sections left empty.
function filterReportList(query) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  let matches = 0;
  for (const section of el('report-list').children) {
    let shown = 0;
    for (const item of section.querySelectorAll('.report-item')) {
      item.hidden = !words.every((word) => item.dataset.searchText.includes(word));
      if (!item.hidden) shown += 1;
    }
    section.hidden = shown === 0;
    matches += shown;
  }
  el('no-matches').hidden = matches > 0;
}

function renderNavigation(manifest) {
  const select = el('nav-select');
  const sections = new Map();

  // Reports arrive in site order, so sections do too.
  for (const report of manifest.reports) {
    if (!sections.has(report.category)) {
      const group = document.createElement('optgroup');
      group.label = report.category;
      select.appendChild(group);

      const section = document.createElement('section');
      const heading = document.createElement('h2');
      heading.textContent = report.category;
      const list = document.createElement('ul');
      list.className = 'reports-list';
      section.append(heading, list);
      el('report-list').appendChild(section);
      sections.set(report.category, { group, list });
    }
    const { group, list } = sections.get(report.category);

    const option = document.createElement('option');
    option.value = report.name;
    option.textContent = report.displayName;
    group.appendChild(option);
    list.appendChild(renderReportItem(report));
  }

  el('report-search').addEventListener('input', (event) => filterReportList(event.target.value));
  select.addEventListener('change', () => {
    window.location.hash = select.value ? `#/${encodeURIComponent(select.value)}` : '#/';
  });

  const dataDate = manifest.dataDate ? `Scryfall card data from ${manifest.dataDate}. ` : '';
  el('generated-at').textContent = `${dataDate}Reports generated ${manifest.generatedAt}.`;
}

function destroyGrid() {
  if (state.gridApi) {
    state.gridApi.destroy();
    state.gridApi = null;
  }
  state.currentReport = null;
  el('download-csv').disabled = true;
}

function showHome() {
  destroyGrid();
  document.body.classList.add('is-home');
  document.title = 'MTG Card Data Reports';
  el('nav-select').value = '';
  el('report-view').hidden = true;
  el('home-view').hidden = false;
}

function filterKey(filter) {
  return `${filter.field}:${filter.keyword}`;
}

function currentSort(gridApi) {
  return gridApi
    .getColumnState()
    .filter((column) => column.sort)
    .sort((a, b) => a.sortIndex - b.sortIndex)
    .map((column) => `${column.colId}:${column.sort}`)
    .join(',');
}

// Apply the sorting and column filters in the URL, or the report's defaults.
function applyView(params) {
  const { gridApi } = state;
  const sorted = (params.get('sort') ?? state.defaultSort)
    .split(',')
    .map((part) => part.split(':'))
    .filter(([colId, sort]) => gridApi.getColumn(colId) && ['asc', 'desc'].includes(sort))
    .map(([colId, sort], sortIndex) => ({ colId, sort, sortIndex }));
  gridApi.applyColumnState({ state: sorted, defaultState: { sort: null } });

  let filters = {};
  try {
    filters = JSON.parse(params.get('filters') ?? '{}') ?? {};
  } catch {
    // A damaged link still opens the report, just unfiltered.
  }
  const known = Object.entries(filters).filter(([colId]) => gridApi.getColumn(colId));
  gridApi.setFilterModel(Object.fromEntries(known));
}

function updateViewUrl(report) {
  if (!state.viewReady) return; // don't drop URL settings that aren't applied yet
  // Grid events arrive late, so the user may already be leaving this report.
  if (parseRoute().name !== report.name) return;
  const params = new URLSearchParams();
  for (const [key, shown] of Object.entries(state.typeFilterState)) {
    if (!shown) params.set(key, '0');
  }
  const sort = currentSort(state.gridApi);
  if (sort !== state.defaultSort) params.set('sort', sort || 'none');
  const filters = state.gridApi.getFilterModel();
  if (Object.keys(filters).length > 0) params.set('filters', JSON.stringify(filters));
  const query = params.toString();
  const hash = `#/${encodeURIComponent(report.name)}${query ? `?${query}` : ''}`;
  history.replaceState(null, '', hash);
}

function renderTypeFilters(report, params) {
  const container = el('report-filters');
  container.replaceChildren();
  state.typeFilterState = {};

  for (const filter of report.typeFilters) {
    const key = filterKey(filter);
    const shown = params.get(key) !== '0';
    state.typeFilterState[key] = shown;

    const label = document.createElement('label');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = shown;
    checkbox.addEventListener('change', () => {
      state.typeFilterState[key] = checkbox.checked;
      state.gridApi?.onFilterChanged();
    });
    label.append(checkbox, ` Show ${filter.label}`);
    container.appendChild(label);
  }
  container.hidden = report.typeFilters.length === 0;
}

function isExternalFilterPresent() {
  return Object.values(state.typeFilterState).some((shown) => !shown);
}

function doesExternalFilterPass(node) {
  for (const [key, shown] of Object.entries(state.typeFilterState)) {
    if (shown) continue;
    const separator = key.indexOf(':');
    const field = key.slice(0, separator);
    const keyword = key.slice(separator + 1);
    const value = node.data[field] || '';
    // Match whole word: "Plane" shouldn't match "Planeswalker"
    const regex = new RegExp(`\\b${keyword}\\b`);
    if (regex.test(value)) return false;
  }
  return true;
}

// Text such as "10", "-1", or "1+*" by its leading number; "*" and the like go last.
function compareAsNumbers(a, b) {
  const [x, y] = [a, b].map((value) => {
    const number = Number.parseFloat(value);
    return Number.isNaN(number) ? Infinity : number;
  });
  return x === y ? String(a).localeCompare(String(b)) : x - y;
}

// "Limited Edition Alpha (LEA)", so sets can be found by name or code.
function setLabel(code) {
  const name = state.manifest.setNames[code];
  return name ? `${name} (${code.toUpperCase()})` : code;
}

// Turn the manifest's sorting options (see Aggregator.column_defs) into comparators.
function toGridColumn({ sortAs, sortField, ...colDef }) {
  if (sortField) {
    colDef.comparator = (_a, _b, nodeA, nodeB) => nodeA.data[sortField] - nodeB.data[sortField];
  } else if (sortAs === 'number') {
    colDef.comparator = compareAsNumbers;
  }
  if (colDef.field === 'set') {
    colDef.valueGetter = ({ data }) => setLabel(data?.set);
  }
  return colDef;
}

function showReport(report, params) {
  document.body.classList.remove('is-home');
  el('home-view').hidden = true;
  el('report-view').hidden = false;
  el('nav-select').value = report.name;

  if (state.currentReport === report.name) {
    // Only the view changed (e.g. back/forward); sync the toggles and grid.
    renderTypeFilters(report, params);
    if (state.viewReady) {
      applyView(params);
      state.gridApi.onFilterChanged();
    }
    return;
  }

  destroyGrid();
  state.currentReport = report.name;
  document.title = report.displayName;
  el('report-title').textContent = report.displayName;

  // Explanations are trusted HTML rendered from this repository's Markdown.
  const explanation = el('report-explanation');
  explanation.innerHTML = report.explanationHtml;
  explanation.hidden = !report.explanationHtml;

  el('report-scope').textContent = `Cards counted: ${report.scope}`;

  renderTypeFilters(report, params);

  if (typeof agGrid === 'undefined') {
    showError(
      "The table library (AG Grid) didn't load from cdn.jsdelivr.net. " +
        'Check your connection or content blocker, then reload the page.'
    );
    return;
  }

  const gridOptions = {
    theme: 'legacy',
    columnDefs: report.columnDefs.map(toGridColumn),
    rowData: null,
    loading: true,
    suppressCellFocus: isTouchDevice,
    defaultColDef: {
      sortable: true,
      filter: true,
      resizable: true,
      minWidth: 80,
    },
    components: {
      cardLinkRenderer: CardLinkRenderer,
    },
    pagination: true,
    paginationPageSize: 100,
    isExternalFilterPresent,
    doesExternalFilterPass,
    onSortChanged: () => updateViewUrl(report),
    onFilterChanged: () => updateViewUrl(report),
    onFirstDataRendered: (event) => {
      // Fit columns to their content, except wrapping card lists: on one line those
      // push the other columns off screen. AG Grid's autoSizeAllColumns ignores
      // suppressAutoSize, so skip them here; they flex to fill the remaining width.
      const columns = event.api.getColumns().filter((c) => !c.getColDef().suppressAutoSize);
      event.api.autoSizeColumns(columns, false);
    },
  };

  const gridApi = agGrid.createGrid(el('myGrid'), gridOptions);
  state.gridApi = gridApi;
  state.defaultSort = currentSort(gridApi);
  state.viewReady = false;

  loadReportData(report)
    .then((data) => {
      if (state.gridApi !== gridApi) return; // navigated away meanwhile
      gridApi.setGridOption('rowData', data);
      gridApi.setGridOption('loading', false);
      // Read the URL again: toggles may have changed while the data loaded.
      applyView(parseRoute().params);
      state.viewReady = true;
      el('download-csv').disabled = false;
      updateViewUrl(report);
    })
    .catch((error) => {
      console.error('Error loading data:', error);
      if (state.gridApi !== gridApi) return;
      gridApi.setGridOption('loading', false);

      // Create error element using DOM API to prevent XSS
      const errorSpan = document.createElement('span');
      errorSpan.className = 'error-message';
      errorSpan.textContent = `Error loading data: ${error.message}`;

      gridApi.setGridOption('overlayNoRowsTemplate', errorSpan.outerHTML);
      gridApi.showNoRowsOverlay();
    });
}

function route() {
  showError('');
  const { name, params } = parseRoute();
  if (!name) {
    showHome();
    return;
  }
  const report = state.reportsByName.get(name);
  if (!report) {
    showHome();
    showError(`Unknown report "${name}".`);
    return;
  }
  showReport(report, params);
}

el('download-csv').addEventListener('click', () => {
  state.gridApi?.exportDataAsCsv({ fileName: `${state.currentReport}.csv` });
});

fetchJson('manifest.json')
  .then((manifest) => {
    state.manifest = manifest;
    for (const report of manifest.reports) {
      state.reportsByName.set(report.name, report);
    }
    renderNavigation(manifest);
    window.addEventListener('hashchange', route);
    route();
  })
  .catch((error) => {
    console.error('Error loading manifest:', error);
    showError(`Error loading reports: ${error.message}`);
  });
