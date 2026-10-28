/* Recover persisted messages after reconnects; never apply a stale context. */
(() => {
    let revision = 0;
    let busy = false;
    function context() {
        if (window.chatStudentContext) {
            const c = window.chatStudentContext;
            return {key: JSON.stringify(c), url: '/api/alumno/historial?trabajo=' + encodeURIComponent(c.caso_id + ':' + c.session_id)};
        }
        if (!window.alumnoActual || !sesionVisibleActual()) return null;
        const key = window.alumnoActual + ':' + sesionVisibleActual();
        return {key, url: '/api/docente/historial/' + encodeURIComponent(window.alumnoActual) + qsCasoAlumno()};
    }
    function render(id, rows) {
        const node = document.getElementById(id);
        if (!node) return;
        const signature = JSON.stringify(rows);
        if (node.dataset.historySignature === signature) return;
        const nearBottom = node.scrollHeight - node.scrollTop - node.clientHeight < 80;
        const scroll = node.scrollTop;
        node.innerHTML = '';
        rows.forEach(m => pintar(node, m.from, m.msg));
        node.dataset.historySignature = signature;
        if (!nearBottom) node.scrollTop = scroll;
    }
    window.syncIndividualChats = async function() {
        if (busy) { revision++; return; }
        const c = context();
        if (!c) return;
        busy = true;
        const token = ++revision;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 15000);
        try {
            const response = await fetch(c.url, {cache: 'no-store', signal: controller.signal});
            if (!response.ok) throw new Error('HTTP ' + response.status);
            const data = await response.json();
            if (token !== revision || c.key !== context()?.key) return;
            if (window.chatStudentContext) {
                const expected = window.chatStudentContext;
                if (data.alumno_id !== expected.user || Number(data.caso_id) !== Number(expected.caso_id) || Number(data.session_id) !== Number(expected.session_id)) return;
            }
            render('chat-ia', data.hist_ia || []);
            const docs = data.hist_doc || [];
            if (window.chatStudentContext) render('chat-docente', docs);
            else {
                const isPeer = m => m.canal === 'Evaluacion' || /Compañero|Eval de/.test(m.from || '');
                render('chat-docente', docs.filter(m => !isPeer(m)));
                render('chat-pares', docs.filter(isPeer));
            }
        } catch (error) {
            console.warn('No se pudo recuperar el historial', error);
        } finally {
            clearTimeout(timeout);
            busy = false;
            if (token !== revision) window.syncIndividualChats();
        }
    };
    socket.on('connect', window.syncIndividualChats);
    window.addEventListener('focus', window.syncIndividualChats);
    setInterval(() => { if (!document.hidden) window.syncIndividualChats(); }, 5000);
    window.syncIndividualChats();
})();
