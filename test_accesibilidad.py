"""Accesibilidad básica de las plantillas y de la hoja de estilos: nombres de campos, viewport, saltar al contenido y contraste.

No reemplaza una revisión con lector de pantalla, teclado, ampliación y contraste en uso real: evita volver atrás en lo ya corregido.
"""
import os
import re
import unittest
from html.parser import HTMLParser

AQUI = os.path.dirname(os.path.abspath(__file__))
CONTROLES = ("input", "textarea", "select")
OMITIR = {"hidden", "submit", "button", "reset", "image"}


class Auditor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.labels_for, self.controles, self.en_label, self.viewport, self.lang = set(), [], 0, False, None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "meta" and a.get("name", "").lower() == "viewport":
            self.viewport = True
        if tag == "label":
            self.en_label += 1
            if "for" in a:
                self.labels_for.add(a["for"])
        if tag in CONTROLES:
            tipo = a.get("type", "text").lower() if tag == "input" else tag
            if tipo not in OMITIR:
                self.controles.append((a.get("id", ""), a.get("name", ""), bool(a.get("aria-label") or a.get("aria-labelledby") or a.get("title")),
                                       self.en_label > 0, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag == "label" and self.en_label:
            self.en_label -= 1


def auditar(plantilla):
    texto = open(os.path.join(AQUI, "templates", plantilla), encoding="utf-8").read()
    p = Auditor()
    p.feed(texto)
    sin_nombre = [(i or n, linea) for i, n, nombre, envuelto, linea in p.controles
                  if not (nombre or envuelto or (i and i in p.labels_for))]
    return texto, p, sin_nombre


def luminancia(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class AccesibilidadTests(unittest.TestCase):
    def test_todos_los_campos_tienen_nombre_accesible(self):
        for plantilla in ("alumno.html", "docente.html", "demo.html", "login.html", "change_password.html", "unirse.html",
                          "email_access.html", "presentacion.html", "resumen.html", "filminas.html"):
            _, _, sin_nombre = auditar(plantilla)
            self.assertEqual(sin_nombre, [], plantilla)

    def test_viewport_y_idioma_en_las_pantallas_del_estudiante(self):
        for plantilla in ("alumno.html", "guia_alumno.html", "guia_docente.html", "demo.html", "login.html", "presentacion.html", "resumen.html", "filminas.html"):
            _, p, _ = auditar(plantilla)
            self.assertTrue(p.viewport, plantilla + " sin viewport")
            self.assertTrue(p.lang, plantilla + " sin lang")

    def test_saltar_al_contenido_en_la_pantalla_del_estudiante(self):
        texto, _, _ = auditar("alumno.html")
        self.assertIn('class="skip-link" href="#contenido"', texto)
        self.assertIn('id="contenido" role="main"', texto)
        css = open(os.path.join(AQUI, "static", "style.css"), encoding="utf-8").read()
        self.assertIn(".skip-link:focus", css)

    def test_contraste_de_los_colores_de_la_aplicacion(self):
        css = open(os.path.join(AQUI, "static", "style.css"), encoding="utf-8").read()
        v = dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6});", css))
        blanco = "#ffffff"
        pares = [("botón primary", blanco, v["primary"]), ("botón secondary", blanco, v["ia"]), ("botón warning", blanco, v["docente"]),
                 ("badge success", blanco, v["success"]), ("texto primary", v["primary"], blanco), ("texto ia", v["ia"], v["ia-light"]),
                 ("texto docente", v["docente"], v["docente-light"]), ("texto alumno", v["alumno"], v["alumno-light"]),
                 ("texto success", v["success"], v["success-light"]), ("danger", v["danger"], blanco),
                 ("muted sobre blanco", v["text-muted"], blanco), ("muted sobre fondo", v["text-muted"], v["bg-app"]),
                 ("muted sobre chat", v["text-muted"], v["bg-chat"]), ("principal", v["text-main"], blanco)]
        for nombre, a, b in pares:
            self.assertGreaterEqual(contraste(a, b), 4.5, "%s: %s sobre %s = %.2f" % (nombre, a, b, contraste(a, b)))

    def test_se_respeta_la_reduccion_de_movimiento_y_el_foco_visible(self):
        css = open(os.path.join(AQUI, "static", "style.css"), encoding="utf-8").read()
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("button:focus-visible", css)


if __name__ == "__main__":
    unittest.main()
