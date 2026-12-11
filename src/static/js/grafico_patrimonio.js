(function () {
    const scriptDados = document.getElementById('dados-patrimonio');
    const container = document.getElementById('grafico-patrimonio');
    if (!scriptDados || !container) return;

    const dados = JSON.parse(scriptDados.textContent || '[]');
    if (!dados.length) {
        container.innerHTML = '<p class="subtitulo">Sem dados suficientes para exibir o gráfico.</p>';
        return;
    }

    const largura = 760;
    const altura = 240;
    const pad = { top: 20, right: 20, bottom: 36, left: 72 };
    const areaW = largura - pad.left - pad.right;
    const areaH = altura - pad.top - pad.bottom;

    const todosValores = dados.flatMap(d => [d.patrimonio_liquido, d.total_caixa, d.total_investido]);
    let minVal = Math.min(0, ...todosValores);
    let maxVal = Math.max(...todosValores);
    if (maxVal === minVal) {
        maxVal = minVal + 100;
    }
    const margem = (maxVal - minVal) * 0.1;
    maxVal += margem;
    if (minVal < 0) minVal -= margem;

    const x = (i) => {
        if (dados.length === 1) return pad.left + areaW / 2;
        return pad.left + (i / (dados.length - 1)) * areaW;
    };
    const y = (v) => pad.top + areaH - ((v - minVal) / (maxVal - minVal)) * areaH;

    const formatarBRL = (v) =>
        'R$ ' + Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    const series = [
        { chave: 'total_caixa', cor: '#10B981', larguraLinha: 2 },
        { chave: 'total_investido', cor: '#F59E0B', larguraLinha: 2 },
        { chave: 'patrimonio_liquido', cor: '#4F46E5', larguraLinha: 3 },
    ];

    let svg = `<svg viewBox="0 0 ${largura} ${altura}" class="grafico-svg" role="img" aria-label="Gráfico de evolução patrimonial">`;

    // Linhas horizontais de referência
    const passos = 4;
    for (let i = 0; i <= passos; i++) {
        const valor = minVal + ((maxVal - minVal) * i) / passos;
        const posY = y(valor);
        svg += `<line x1="${pad.left}" y1="${posY}" x2="${largura - pad.right}" y2="${posY}" stroke="#E3E6EF" stroke-dasharray="3 3" />`;
        svg += `<text x="${pad.left - 8}" y="${posY + 4}" text-anchor="end" font-size="11" fill="#6B7280">${formatarBRL(valor)}</text>`;
    }

    // Séries (linhas + pontos)
    for (const serie of series) {
        const pontos = dados.map((d, i) => `${x(i)},${y(d[serie.chave])}`).join(' ');
        if (dados.length > 1) {
            svg += `<polyline fill="none" stroke="${serie.cor}" stroke-width="${serie.larguraLinha}" stroke-linecap="round" stroke-linejoin="round" points="${pontos}" />`;
        }
        dados.forEach((d, i) => {
            const titulo = `${d.data} — ${formatarBRL(d[serie.chave])}`;
            svg += `<circle cx="${x(i)}" cy="${y(d[serie.chave])}" r="4" fill="${serie.cor}"><title>${titulo}</title></circle>`;
        });
    }

    // Rótulos do eixo X (evita poluição se houver muitas datas)
    const maxRotulos = 6;
    const intervalo = Math.max(1, Math.ceil(dados.length / maxRotulos));
    dados.forEach((d, i) => {
        if (i % intervalo === 0 || i === dados.length - 1) {
            svg += `<text x="${x(i)}" y="${altura - 10}" text-anchor="middle" font-size="11" fill="#6B7280">${d.data}</text>`;
        }
    });

    svg += '</svg>';
    container.innerHTML = svg;
})();
