// Form page: raion list follows the oblast; drag-and-drop timetable file; example + period label.
(function () {
  var dataEl = document.getElementById("regions-data");
  if (!dataEl) return;
  var regions = JSON.parse(dataEl.textContent);
  var oblast = document.getElementById("oblast");
  var raion = document.getElementById("raion");

  function option(value, text) {
    var opt = document.createElement("option");
    opt.value = value;
    opt.textContent = text;
    return opt;
  }

  function fillRaions() {
    var keep = raion.dataset.selected || raion.value;
    var list = regions[oblast.value] || [];
    raion.innerHTML = "";
    raion.appendChild(option("", list.length ? "Оберіть район" : "Спершу оберіть область"));
    list.forEach(function (name) {
      var opt = option(name || "__whole__", name || "Уся територія");
      if (opt.value === keep || list.length === 1) opt.selected = true;
      raion.appendChild(opt);
    });
    raion.disabled = !list.length;
    raion.dataset.selected = "";
  }
  oblast.addEventListener("change", fillRaions);
  fillRaions();

  // ---- dropzone
  var zone = document.getElementById("dropzone");
  var input = document.getElementById("timetable_file");
  var nameEl = document.getElementById("file-name");
  function showFile() {
    var f = input.files && input.files[0];
    zone.classList.toggle("has-file", !!f);
    nameEl.textContent = f ? f.name : "";
  }
  input.addEventListener("change", showFile);
  ["dragenter", "dragover"].forEach(function (ev) {
    zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("is-over"); });
  });
  ["dragleave", "drop"].forEach(function (ev) {
    zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.remove("is-over"); });
  });
  zone.addEventListener("drop", function (e) {
    if (e.dataTransfer && e.dataTransfer.files.length) {
      input.files = e.dataTransfer.files;
      showFile();
    }
  });
  showFile();

  // ---- example timetable
  var example = JSON.parse(document.getElementById("example-data").textContent);
  document.getElementById("fill-example").addEventListener("click", function (e) {
    e.preventDefault();
    document.getElementById("timetable").value = example;
  });

  // ---- period label in the collapsed summary
  var from = document.querySelector('input[name="date_from"]');
  var to = document.querySelector('input[name="date_to"]');
  var label = document.getElementById("period-label");
  function fmt(v) { var p = (v || "").split("-"); return p.length === 3 ? p[2] + "." + p[1] + "." + p[0] : v; }
  function updateLabel() { label.textContent = fmt(from.value) + " — " + fmt(to.value); }
  from.addEventListener("change", updateLabel);
  to.addEventListener("change", updateLabel);
  updateLabel();
})();
