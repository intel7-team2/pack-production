// deck viewer: present mode (default), ?all=1 stacked, ?s=N single (capture)
(() => {
  const q = new URLSearchParams(location.search);
  const slides = [...document.querySelectorAll(".slide")];
  const body = document.body;
  if (q.get("capture")) body.classList.add("capture");
  if (q.get("s")) {
    const n = +q.get("s");
    slides.forEach((el, i) => { if (i + 1 !== n) el.remove(); });
    body.classList.add("single");
    return;
  }
  if (q.get("all")) { body.classList.add("all"); return; }

  body.classList.add("present");
  const nav = document.getElementById("nav");
  const list = document.getElementById("navlist");
  const pgn = document.getElementById("pgn");
  let cur = 0;

  const fit = () => {
    const k = Math.min(innerWidth / 1600, innerHeight / 900);
    slides.forEach((el) => { el.style.transform = `scale(${k}) translate(-50%,-50%)`; });
  };
  const show = (i) => {
    cur = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach((el, k) => el.classList.toggle("on", k === cur));
    [...list.children].forEach((li, k) => li.classList.toggle("cur", k === cur));
    pgn.textContent = `${cur + 1} / ${slides.length}`;
    history.replaceState(null, "", "#" + (cur + 1));
  };
  slides.forEach((el, i) => {
    const li = document.createElement("li");
    li.innerHTML = `<b>${i + 1}</b><span>${el.dataset.title}</span>${el.dataset.wip ? '<span class="w">작성 중</span>' : ""}<em>${el.dataset.sec || ""}</em>`;
    li.onclick = (e) => { e.stopPropagation(); show(i); nav.classList.remove("open"); };
    list.appendChild(li);
  });
  const toggleNav = () => nav.classList.toggle("open");
  document.getElementById("navbtn").onclick = (e) => { e.stopPropagation(); toggleNav(); };
  nav.onclick = (e) => { e.stopPropagation(); if (e.target === nav) nav.classList.remove("open"); };

  document.addEventListener("click", (e) => {
    const j = e.target.closest(".jump");
    if (j) return show(+j.dataset.to - 1);
    show(cur + 1);
  });
  document.addEventListener("contextmenu", (e) => { e.preventDefault(); show(cur - 1); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return nav.classList.remove("open");
    if (e.key === "g" || e.key === "G") return toggleNav();
    if (nav.classList.contains("open")) return;
    if (["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"].includes(e.key)) { e.preventDefault(); show(cur + 1); }
    if (["ArrowLeft", "ArrowUp", "PageUp", "Backspace"].includes(e.key)) { e.preventDefault(); show(cur - 1); }
    if (e.key === "Home") show(0);
    if (e.key === "End") show(slides.length - 1);
  });
  addEventListener("resize", fit);
  fit();
  show((parseInt(location.hash.slice(1), 10) || 1) - 1);
})();
