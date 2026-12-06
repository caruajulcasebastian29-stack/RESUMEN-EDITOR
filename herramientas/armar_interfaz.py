"""Arma la interfaz profesional sobre interfaz/index.html: estilos, barra lateral, barra superior y estado del equipo.
No toca la lógica de la app. Se puede correr varias veces: si ya está armada, no hace nada."""
import re, sys
from pathlib import Path
ruta = Path(sys.argv[1]); s = ruta.read_text(encoding="utf-8")
css = (Path(__file__).parent / "estilo-interfaz.css").read_text(encoding="utf-8")
if 'class="lateral"' in s:
    print("la interfaz ya tiene el armazón nuevo; no se cambia nada"); raise SystemExit(0)
s = re.sub(r"<style>.*?</style>", "<style>\n" + css + "</style>", s, count=1, flags=re.S)
s = s.replace('<meta name="viewport" content="width=device-width, initial-scale=1">',
              '<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="color-scheme" content="dark">')
ic = {
 "inicio": '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 9h18M8 5v4M16 5v4"/></svg>',
 "aprender": '<svg viewBox="0 0 24 24"><path d="M12 5c-3-2-7-2-9-1v14c2-1 6-1 9 1 3-2 7-2 9-1V4c-2-1-6-1-9 1z"/><path d="M12 5v14"/></svg>',
 "personaje": '<svg viewBox="0 0 24 24"><circle cx="12" cy="13" r="6"/><path d="M7 9 5 4l5 3M17 9l2-5-5 3"/><circle cx="10" cy="13" r=".6"/><circle cx="14" cy="13" r=".6"/></svg>',
 "ajustes": '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg>',
 "ayuda": '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/></svg>',
}
logo = ('<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true"><rect x="1" y="7" width="32" height="24" rx="4" fill="#252a34" stroke="#f5b83d" stroke-width="1.5"/>'
        '<path d="M1 12h32" stroke="#f5b83d" stroke-width="1.5"/><path d="M3 3l30 0" stroke="#f5b83d" stroke-width="5" stroke-dasharray="4 3" transform="rotate(-8 3 6)"/>'
        '<path d="M14 17v9l7-4.5z" fill="#f5b83d"/></svg>')
shell = f'''<div class="app">
<aside class="lateral" aria-label="Secciones">
  <div class="marca-app">{logo}<div><b>Resumen Editor</b><small>Edición de resúmenes</small></div></div>
  <button class="nav activo" id="btn-inicio" data-vista="inicio">{ic["inicio"]}Proyectos</button>
  <div class="nav-grupo">Cerebro de la app</div>
  <button class="nav" id="btn-aprender" data-vista="aprender">{ic["aprender"]}Aprender</button>
  <button class="nav" id="btn-personaje" data-vista="personaje">{ic["personaje"]}Personaje</button>
  <div class="nav-grupo">Sistema</div>
  <button class="nav" id="btn-ajustes">{ic["ajustes"]}Ajustes</button>
  <button class="nav" id="btn-ayuda">{ic["ayuda"]}Ayuda</button>
  <div class="pie">Versión <span id="version"></span></div>
</aside>
<div class="contenido">
<header class="superior">
  <div><h1 id="titulo-vista">Proyectos</h1><div class="ruta" id="ruta-vista">Tus resúmenes y los que están en proceso</div></div>
  <div class="espacio"></div>
  <div class="estado-sistema" id="estado-sistema" title="Estado del equipo"><i></i><span>Equipo listo</span></div>
</header>'''
s = re.sub(r"<header>.*?</header>", shell, s, count=1, flags=re.S)
s = s.replace("</main>", "</main>\n</div>\n</div>", 1)
extra = '''<script>
/* Armazón de la interfaz: sección activa, título de la página y estado del equipo. No cambia la lógica de la app. */
(() => {
  const textos = {
    inicio: ["Proyectos", "Tus resúmenes y los que están en proceso"],
    proyecto: ["Proyecto", "Del resumen de Resumen Labs al video final"],
    aprender: ["Aprender", "Lo que la app estudia de los videos de referencia"],
    personaje: ["Personaje", "Cómo habla y reacciona el mapache"],
  };
  const marcar = (vista) => {
    document.querySelectorAll(".lateral .nav[data-vista]").forEach(b =>
      b.classList.toggle("activo", b.dataset.vista === vista || (vista === "proyecto" && b.dataset.vista === "inicio")));
    const [t, r] = textos[vista] || textos.inicio;
    const nombre = vista === "proyecto" ? (document.getElementById("titulo").textContent || "").trim() : "";
    document.getElementById("titulo-vista").textContent = nombre || t;
    document.getElementById("ruta-vista").textContent = r;
  };
  const original = mostrar;
  mostrar = (vista) => { original(vista); marcar(vista); };
  new MutationObserver(() => { if (!document.getElementById("vista-proyecto").classList.contains("oculto")) marcar("proyecto"); })
    .observe(document.getElementById("titulo"), { childList: true, characterData: true, subtree: true });
  const salud = document.getElementById("salud"), chip = document.getElementById("estado-sistema");
  const revisar = () => {
    const mal = !salud.classList.contains("oculto");
    chip.classList.toggle("mal", mal);
    chip.querySelector("span").textContent = mal ? "Revisa el equipo" : "Equipo listo";
  };
  new MutationObserver(revisar).observe(salud, { attributes: true, attributeFilter: ["class"] });
  revisar();
  chip.style.cursor = "pointer";
  chip.addEventListener("click", () => document.getElementById("btn-ayuda").click());
})();
</script>
</body>'''
s = s.replace("</body>", extra, 1)
ruta.write_text(s, encoding="utf-8")
print("listo", len(s.splitlines()))
