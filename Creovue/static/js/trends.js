document.addEventListener("DOMContentLoaded", function () {
  const regionSelect = document.getElementById("region-select");
  const categorySelect = document.getElementById("category-select");
  const keywordSearch = document.getElementById("keyword-search");
  const refreshBtn = document.getElementById("refresh-data");
  const retryBtn = document.getElementById("retry-trends-btn");
  const errorBox = document.getElementById("trends-error");
  const errorText = document.getElementById("trends-error-text");
  const lastUpdated = document.getElementById("last-updated");
  const skeleton = document.getElementById("trends-skeleton");
  const exportCsvBtn = document.getElementById("export-csv-btn");
  const toggleCatBtn = document.getElementById("toggle-cat-table");
  const catChartWrap = document.getElementById("category-chart-wrap");
  const catList = document.getElementById("category-list");

  let allKeywords = [];
  let latestCategories = Array.isArray(window.__INITIAL_CATEGORIES__) ? window.__INITIAL_CATEGORIES__ : [];
  let categoryChart = null;

  function renderCategoryChart(distribution) {
    latestCategories = distribution || [];
    const canvas = document.getElementById("categoryChart");
    if (!canvas || typeof Chart === "undefined") return;

    const isDark = document.documentElement.getAttribute("data-theme") !== "light";
    const textColor = isDark ? "#D1D5DB" : "#334155";
    const gridColor = isDark ? "rgba(255,255,255,0.08)" : "rgba(15,23,42,0.08)";

    if (categoryChart) categoryChart.destroy();
    const top = latestCategories.slice(0, 6);
    categoryChart = new Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: top.map((c) => c.name),
        datasets: [{
          label: "Share (%)",
          data: top.map((c) => c.percentage),
          backgroundColor: ["#3E63DD", "#A259FF", "#22C55E", "#F59E0B", "#06B6D4", "#EC4899"],
          borderRadius: 6
        }]
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: textColor }, grid: { color: gridColor } },
          y: { ticks: { color: textColor }, grid: { display: false } }
        }
      }
    });
  }

  function updateKeywords(keywords) {
    allKeywords = keywords || [];
    const filterTerm = (keywordSearch && keywordSearch.value ? keywordSearch.value : "").trim().toLowerCase();
    const filtered = filterTerm
      ? allKeywords.filter((kw) => (kw.name || "").toLowerCase().includes(filterTerm))
      : allKeywords;

    const container = document.getElementById("keywords-container");
    container.replaceChildren();
    if (!filtered.length) {
      const p = document.createElement("p");
      p.className = "text-muted mb-0";
      p.textContent = filterTerm ? "No matching keywords found." : "No keyword data available.";
      container.appendChild(p);
      return;
    }
    filtered.forEach((kw) => {
      const span = document.createElement("span");
      span.className = "keyword-badge tabular-nums";
      span.title = `Score: ${kw.trend_score || 0}`;
      span.textContent = kw.name || "";
      container.appendChild(span);
    });
  }

  function updateCategoryDistribution(distribution) {
    catList.replaceChildren();
    if (!distribution || !distribution.length) {
      const li = document.createElement("li");
      li.className = "list-group-item text-muted";
      li.textContent = "No category distribution available.";
      catList.appendChild(li);
      renderCategoryChart([]);
      return;
    }
    distribution.forEach((cat) => {
      const item = document.createElement("li");
      item.className = "list-group-item d-flex justify-content-between align-items-center";
      const nameSpan = document.createElement("span");
      nameSpan.textContent = cat.name || "";
      const badge = document.createElement("span");
      badge.className = "badge bg-success tabular-nums";
      badge.textContent = `${cat.percentage}%`;
      item.appendChild(nameSpan);
      item.appendChild(badge);
      catList.appendChild(item);
    });
    renderCategoryChart(distribution);
  }

  function updateTopChannels(channels) {
    const list = document.getElementById("channels-list");
    list.replaceChildren();
    if (!channels || !channels.length) {
      const li = document.createElement("li");
      li.className = "list-group-item text-muted";
      li.textContent = "No top channel data available.";
      list.appendChild(li);
      return;
    }
    channels.forEach((channel) => {
      const item = document.createElement("li");
      item.className = "list-group-item d-flex align-items-center gap-3";
      if (channel.avatar_url) {
        const img = document.createElement("img");
        img.src = channel.avatar_url;
        img.alt = channel.name || "Channel avatar";
        img.width = 40;
        img.height = 40;
        img.loading = "lazy";
        img.className = "channel-avatar";
        item.appendChild(img);
      }
      const info = document.createElement("div");
      info.className = "min-w-0";
      const title = document.createElement("div");
      title.className = "fw-semibold text-truncate";
      title.textContent = channel.name || "";
      const subs = document.createElement("div");
      subs.className = "text-muted small tabular-nums";
      subs.textContent = `${channel.subscribers || "0"} subscribers${channel.category ? " · " + channel.category : ""}`;
      info.appendChild(title);
      info.appendChild(subs);
      item.appendChild(info);
      list.appendChild(item);
    });
  }

  async function fetchAndUpdateData() {
    const region = regionSelect.value;
    const category = categorySelect.value;
    const params = new URLSearchParams({ region });
    if (category) params.set("category", category);

    const nextUrl = `${window.location.pathname}?${params.toString()}`;
    window.history.replaceState({}, "", nextUrl);
    if (exportCsvBtn) exportCsvBtn.href = `/trends/export.csv?${params.toString()}`;

    if (skeleton) skeleton.classList.remove("d-none");
    try {
      const response = await fetch(`/api/trend_data?${params.toString()}`);
      const data = await response.json();

      if (!response.ok || data.error) {
        errorText.textContent = data.error || "Unable to fetch trend data.";
        errorBox.classList.remove("d-none");
      } else {
        errorBox.classList.add("d-none");
      }

      updateKeywords(data.trending_keywords || []);
      updateCategoryDistribution(data.category_distribution || []);
      updateTopChannels(data.top_channels || []);

      if (data.updated_at && lastUpdated) {
        lastUpdated.textContent = `Updated ${data.updated_at}`;
      }
    } catch (err) {
      errorText.textContent = "Network error while fetching trend data.";
      errorBox.classList.remove("d-none");
    } finally {
      if (skeleton) skeleton.classList.add("d-none");
    }
  }

  if (toggleCatBtn) {
    toggleCatBtn.addEventListener("click", function () {
      const showingTable = !catList.classList.contains("d-none");
      catList.classList.toggle("d-none", showingTable);
      catChartWrap.classList.toggle("d-none", !showingTable);
      toggleCatBtn.textContent = showingTable ? "Table" : "Chart";
    });
  }

  if (keywordSearch) keywordSearch.addEventListener("input", () => updateKeywords(allKeywords));
  regionSelect.addEventListener("change", fetchAndUpdateData);
  categorySelect.addEventListener("change", fetchAndUpdateData);
  refreshBtn.addEventListener("click", fetchAndUpdateData);
  if (retryBtn) retryBtn.addEventListener("click", fetchAndUpdateData);

  window.addEventListener("creovue:theme-change", () => renderCategoryChart(latestCategories));
  renderCategoryChart(latestCategories);

  // Detect visitor's current home country from browser timezone/locale when no ?region= is set
  function detectBrowserCountry() {
    const tzMap = {
      "Africa/Lagos": "NG", "Africa/Johannesburg": "ZA", "Africa/Nairobi": "KE",
      "Africa/Accra": "GH", "Africa/Cairo": "EG", "Africa/Addis_Ababa": "ET",
      "Africa/Dar_es_Salaam": "TZ", "Europe/London": "GB", "Europe/Berlin": "DE",
      "Europe/Paris": "FR", "Europe/Madrid": "ES", "Europe/Rome": "IT",
      "America/Toronto": "CA", "America/Vancouver": "CA", "America/Mexico_City": "MX",
      "America/Sao_Paulo": "BR", "America/Argentina/Buenos_Aires": "AR",
      "America/Bogota": "CO", "America/Santiago": "CL", "Asia/Kolkata": "IN",
      "Asia/Calcutta": "IN", "Asia/Tokyo": "JP", "Asia/Seoul": "KR",
      "Asia/Singapore": "SG", "Asia/Dubai": "AE", "Asia/Riyadh": "SA",
      "Asia/Jerusalem": "IL", "Europe/Istanbul": "TR", "Australia/Sydney": "AU",
      "Australia/Melbourne": "AU", "Pacific/Auckland": "NZ"
    };
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (tz && tzMap[tz]) return tzMap[tz];
    } catch (e) {}
    const langs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || ""];
    for (const lang of langs) {
      const parts = String(lang).split("-");
      if (parts.length >= 2 && parts[1].length === 2) {
        return parts[1].toUpperCase();
      }
    }
    return null;
  }

  const urlParams = new URLSearchParams(window.location.search);
  if (!urlParams.has("region")) {
    const browserCountry = detectBrowserCountry();
    if (browserCountry && browserCountry !== regionSelect.value) {
      const hasOption = Array.from(regionSelect.options).some((opt) => opt.value === browserCountry);
      if (hasOption) {
        regionSelect.value = browserCountry;
        fetchAndUpdateData();
      }
    }
  }
});
