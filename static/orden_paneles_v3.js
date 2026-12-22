
/*
  Orden visual de paneles v3:
  1. Charla con la IA
  2. Chat con el Docente
  3. Devoluciones Recibidas

  Funciona tanto en alumno.html como en docente.html.
*/

(function () {
  function normalizar(txt) {
    return (txt || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function contiene(el, texto) {
    return normalizar(el.textContent).includes(normalizar(texto));
  }

  function tituloDeCaja(caja) {
    const h = caja.querySelector("h1,h2,h3,h4,strong");
    return h ? h.textContent : caja.textContent;
  }

  function encontrarContenedoresDePaneles() {
    const posibles = Array.from(document.querySelectorAll(
      ".container, #panel-chats, .dashboard-grid, .panel-grid, .chat-grid, .comunicacion-grid-v2, .comunicacion-2col"
    ));

    return posibles.filter(contenedor => {
      const cajas = Array.from(contenedor.children).filter(hijo =>
        hijo.classList && (
          hijo.classList.contains("box") ||
          hijo.querySelector?.(".chat-box") ||
          contiene(hijo, "Charla con la IA") ||
          contiene(hijo, "Chat con el Docente") ||
          contiene(hijo, "Devoluciones Recibidas")
        )
      );

      const texto = normalizar(contenedor.textContent);
      const tieneIA = texto.includes("charla con la ia") || texto.includes("monitor: alumno") || texto.includes("alumno ↔ ia");
      const tieneDocente = texto.includes("chat con el docente") || texto.includes("bandeja: chat directo");
      const tieneDevoluciones = texto.includes("devoluciones recibidas") || texto.includes("rubricas de pares") || texto.includes("rúbricas de pares");

      return cajas.length >= 2 && (tieneIA || tieneDocente || tieneDevoluciones);
    });
  }

  function ordenarPaneles(contenedor) {
    const hijos = Array.from(contenedor.children);

    const panelIA = hijos.find(h => contiene(h, "Charla con la IA") || contiene(h, "Monitor: Estudiante") || contiene(h, "Estudiante ↔ IA"));
    const panelDocente = hijos.find(h => contiene(h, "Chat con el Docente") || contiene(h, "Bandeja: Chat Directo"));
    const panelDevoluciones = hijos.find(h => contiene(h, "Devoluciones Recibidas") || contiene(h, "Rúbricas de Pares"));

    const ordenDeseado = [panelIA, panelDocente, panelDevoluciones].filter(Boolean);

    if (ordenDeseado.length < 2) return;

    contenedor.classList.add("orden-paneles-v3");

    ordenDeseado.forEach(panel => {
      contenedor.appendChild(panel);
    });

    hijos
      .filter(h => !ordenDeseado.includes(h))
      .forEach(h => contenedor.appendChild(h));

    if (panelIA) {
      panelIA.classList.add("panel-ia-principal");
      panelIA.style.order = "1";
    }

    if (panelDocente) {
      panelDocente.classList.add("panel-docente-principal");
      panelDocente.style.order = "2";
    }

    if (panelDevoluciones) {
      panelDevoluciones.classList.add("panel-devoluciones");
      panelDevoluciones.style.order = "3";
    }
  }

  function moverDebatePrimeroSiExiste() {
    const titulos = Array.from(document.querySelectorAll("h2.section-title"));
    const tituloDebate = titulos.find(h => normalizar(h.textContent).includes("debate del aula"));
    const tituloPaneles = titulos.find(h =>
      normalizar(h.textContent).includes("paneles de comunicacion") ||
      normalizar(h.textContent).includes("trabajo individual")
    );

    if (!tituloDebate || !tituloPaneles || tituloDebate === tituloPaneles) return;

    const padre = tituloPaneles.parentNode;
    const bloque = [];
    let actual = tituloDebate;

    while (actual) {
      bloque.push(actual);
      actual = actual.nextElementSibling;
      if (actual && actual.matches && actual.matches("h2.section-title")) break;
    }

    bloque.forEach(nodo => padre.insertBefore(nodo, tituloPaneles));

    tituloDebate.innerHTML = "🌐 1. DEBATE DEL AULA";
    tituloPaneles.innerHTML = "💬 2. TRABAJO INDIVIDUAL Y ACOMPAÑAMIENTO";

    const tituloPares = titulos.find(h => normalizar(h.textContent).includes("revision de pares") || normalizar(h.textContent).includes("mision de revision"));
    if (tituloPares) tituloPares.innerHTML = "🤝 3. REVISIÓN DE PARES";
  }

  function aplicarOrden() {
    document.body.classList.add("ux-aula-v2");
    moverDebatePrimeroSiExiste();
    encontrarContenedoresDePaneles().forEach(ordenarPaneles);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", aplicarOrden);
  } else {
    aplicarOrden();
  }

  // Por si alguna parte del panel docente se carga luego por JS.
  setTimeout(aplicarOrden, 400);
  setTimeout(aplicarOrden, 1200);
})();
