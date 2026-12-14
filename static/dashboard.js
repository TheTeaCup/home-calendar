const preview = document.querySelector("#preview");
if (preview) {
  async function update() {
    if (document.hidden) return;
    try {
      const response = await fetch("/status.json");
      if (response.status === 403) return location.reload();
      if (!response.ok) throw new Error();
      const state = await response.json();
      document.querySelectorAll("[data-value]").forEach((item) => {
        item.textContent = state[item.dataset.value];
      });
    } catch {
      document.querySelector('[data-value="panel"]').textContent = "Disconnected";
    }
  }
  setInterval(update, 15000);
  setInterval(() => {
    if (!document.hidden) preview.src = "/board.png?t=" + Date.now();
  }, 60000);
  document.addEventListener("visibilitychange", update);
}
