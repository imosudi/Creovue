document.addEventListener("DOMContentLoaded", function () {
    const regionSelect = document.getElementById("region-select");
    const categorySelect = document.getElementById("category-select");
    const refreshBtn = document.getElementById("refresh-data");
    const errorBox = document.getElementById("trends-error");
    const lastUpdated = document.getElementById("last-updated");

    async function fetchAndUpdateData() {
        const region = regionSelect.value;
        const category = categorySelect.value;
        const params = new URLSearchParams({ region });
        if (category) params.set("category", category);

        try {
            const response = await fetch(`/api/trend_data?${params.toString()}`);
            const data = await response.json();

            if (!response.ok || data.error) {
                errorBox.textContent = data.error || "Unable to fetch trend data.";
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
            errorBox.textContent = "Network error while fetching trend data.";
            errorBox.classList.remove("d-none");
        }
    }

    function updateKeywords(keywords) {
        const container = document.getElementById("keywords-container");
        container.innerHTML = "";
        if (!keywords.length) {
            container.innerHTML = '<p class="text-muted mb-0">No keyword data available.</p>';
            return;
        }
        keywords.forEach(kw => {
            const span = document.createElement("span");
            span.className = "keyword-badge bg-primary text-white px-3 py-1 rounded";
            span.textContent = kw.name;
            container.appendChild(span);
        });
    }

    function updateCategoryDistribution(distribution) {
        const list = document.getElementById("category-list");
        list.innerHTML = "";
        if (!distribution.length) {
            list.innerHTML = '<li class="list-group-item text-muted">No category distribution available.</li>';
            return;
        }
        distribution.forEach(cat => {
            const item = document.createElement("li");
            item.className = "list-group-item d-flex justify-content-between align-items-center";
            const nameNode = document.createTextNode(cat.name);
            const badge = document.createElement("span");
            badge.className = "badge bg-success";
            badge.textContent = `${cat.percentage}%`;
            item.appendChild(nameNode);
            item.appendChild(badge);
            list.appendChild(item);
        });
    }

    function updateTopChannels(channels) {
        const list = document.getElementById("channels-list");
        list.innerHTML = "";
        if (!channels.length) {
            list.innerHTML = '<li class="list-group-item text-muted">No top channel data available.</li>';
            return;
        }
        channels.forEach(channel => {
            const item = document.createElement("li");
            item.className = "list-group-item d-flex align-items-center";
            if (channel.avatar_url) {
                const img = document.createElement("img");
                img.src = channel.avatar_url;
                img.alt = channel.name;
                img.width = 40;
                img.height = 40;
                img.className = "channel-avatar me-3";
                item.appendChild(img);
            }
            const info = document.createElement("div");
            const title = document.createElement("div");
            const strong = document.createElement("strong");
            strong.textContent = channel.name;
            title.appendChild(strong);
            const subs = document.createElement("div");
            subs.className = "text-muted small";
            subs.textContent = `${channel.subscribers} subscribers`;
            info.appendChild(title);
            info.appendChild(subs);
            item.appendChild(info);
            list.appendChild(item);
        });
    }

    regionSelect.addEventListener("change", fetchAndUpdateData);
    categorySelect.addEventListener("change", fetchAndUpdateData);
    refreshBtn.addEventListener("click", fetchAndUpdateData);
});
