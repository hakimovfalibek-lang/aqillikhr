// Birinchi bo'yashdan oldin: sahifa boshqa rangda "yalt" etmasin. CSP ichki skriptni taqiqlaydi, shuning uchun alohida fayl. Mantiq src/lib/theme.tsx bilan bir xil.
(function () {
  var v; try { v = localStorage.getItem("aq:mavzu"); } catch (e) { /* yopiq xotira */ }
  document.documentElement.dataset.theme = v === "light" || v === "dark" ? v : matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
})();
