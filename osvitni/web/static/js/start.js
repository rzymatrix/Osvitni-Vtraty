// Початковий екран: перевіряє форму; розклад читає і розпізнає сервер (POST /dashboard).
(function () {
  try { localStorage.removeItem("osvitni-my-timetable"); } catch (e) {}   // раніше розклад зберігався тут
  var form = document.getElementById("start-form");
  if (!form) return;
  var $ = function (id) { return document.getElementById(id); };
  var zone = $("dropzone"), input = $("start-file"), error = $("start-error"), submit = $("start-submit");
  var data = JSON.parse($("start-data").textContent), oblast = $("start-oblast"), raion = $("start-raion");

  function showError(text) { error.textContent = text; error.hidden = !text; }

  // ---- район залежить від області; порожня назва — область без районів (наприклад, м. Київ)
  function fillRaions() {
    var list = data.regions[oblast.value] || [];
    raion.innerHTML = "";
    if (list.length !== 1) raion.add(new Option("Оберіть район", ""));
    list.forEach(function (name) { raion.add(new Option(name || "Уся територія", name || data.whole)); });
    if (oblast.value === data.oblast) raion.value = data.raion || data.whole;
    if (raion.selectedIndex < 0) raion.selectedIndex = 0;
  }
  oblast.addEventListener("change", fillRaions);

  // ---- файл
  function showFile() {
    var f = input.files[0];
    zone.classList.toggle("has-file", !!f);
    $("start-file-name").textContent = f ? f.name : "";
  }
  input.addEventListener("change", function () { showFile(); showError(""); });
  ["dragenter", "dragover"].forEach(function (n) {
    zone.addEventListener(n, function (e) { e.preventDefault(); zone.classList.add("is-over"); });
  });
  ["dragleave", "drop"].forEach(function (n) {
    zone.addEventListener(n, function (e) { e.preventDefault(); zone.classList.remove("is-over"); });
  });
  zone.addEventListener("drop", function (e) {
    if (e.dataTransfer && e.dataTransfer.files.length) { input.files = e.dataTransfer.files; showFile(); showError(""); }
  });

  form.addEventListener("submit", function (e) {
    var problem = !input.files[0] ? "Спершу завантажте файл розкладу." : !oblast.value ? "Оберіть область." : !raion.value ? "Оберіть район." : "";
    showError(problem);
    if (problem) e.preventDefault(); else submit.disabled = true;
  });
  fillRaions();
  // Також після кнопки «Назад», коли браузер показує збережену копію сторінки.
  window.addEventListener("pageshow", function () { submit.disabled = false; showFile(); });
})();
