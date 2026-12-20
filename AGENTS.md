# Guia para agentes de manutenção

ZapZap é um app desktop PyQt6 que hospeda o WhatsApp Web em perfis
QtWebEngine isolados, um por conta. Este arquivo basta para começar; leia os
outros documentos só quando a tarefa tocar o assunto deles (tabela abaixo).

## Mapa do código

| Caminho | Conteúdo |
|---|---|
| `zapzap/app/` | bootstrap, `SingleApplication`, janela principal |
| `zapzap/features/browser/shell/` | registro de contas, sidebar, grade |
| `zapzap/features/browser/web/` | `WebView`, `PageController`, pop-ups, colar e arrastar |
| `zapzap/features/browser/whatsapp/` | tudo que conversa com o WhatsApp Web: `WhatsAppSession`, comandos JS, ponte `QWebChannel`, scripts injetados |
| `zapzap/features/<feature>/` | notificações, downloads, configurações, dicionários, tray etc. |
| `zapzap/core/` | configuração tipada, ambiente, tema, i18n, diagnóstico |
| `zapzap/ui/primitives/`, `zapzap/ui/components/` | controles básicos e composições visuais reutilizáveis |
| `tests/` | suíte `unittest`; um `test_*.py` por área |

## Leitura sob demanda

| Se a tarefa envolve | Leia |
|---|---|
| uma área do código (contas, janela, downloads, proxy, notificações...) | o arquivo dela em `docs/areas/` (lista em `docs/README.md`) |
| algo que quebrou no WhatsApp Web, scripts injetados, seletores | `docs/whatsapp-boundary.md` |
| camadas, ordem do bootstrap, pacotes | `docs/architecture.md` |
| testes, isolamento Qt, CI | `docs/testing.md` |
| validação em sessão gráfica real | só a seção do recurso em `docs/manual-checks.md` |
| changelog, versão, release, empacotamento, traduções | `docs/maintenance.md` |
| mensagem de commit | `docs/COMMIT_CONVENTION.md` |
| desempenho e plano de refatoração | `docs/architecture-review.md` |
| relatórios, crashes do WebEngine, flags de desempenho, benchmark de memória | o documento específico indicado em `docs/README.md` |
| o que já mudou neste ciclo | só a seção `In development` de `CHANGELOG.md` |

## Regras

- Preserve comportamento, chaves e valores persistidos; migre explicitamente
  quando uma mudança for inevitável.
- Prefira domínios em `zapzap/core/config/settings/`, `ui.primitives` para
  controles básicos, `ui.components` para composições visuais, paleta Qt,
  `QFont` e `Typography`; não coloque widgets reutilizáveis dentro de features.
- Mantenha IDs persistidos separados de rótulos traduzidos.
- Audite páginas, backends e plataformas irmãs quando a mudança for transversal.
- Não considere `offscreen` prova de foco, cursor, compositor ou aparência real.
- Registre toda mudança na seção numérica marcada `In development` de
  `CHANGELOG.md`, inclusive documentação, testes, manutenção interna,
  dependências, empacotamento e workflows.
- Mantenha `zapzap.__version__` numérica e igual à versão em desenvolvimento;
  o ciclo de versão está em `docs/maintenance.md`.
- Mudança estrutural (pacote, feature, teste, script, workflow) atualiza no
  mesmo commit a documentação e os inventários marcados, que
  `tests/test_documentation_structure.py` confere. Uma invariante ou decisão
  nova de uma área vai para o `docs/areas/` dela, num único lugar.
- Após alterar código, sugira uma mensagem Conventional Commits
  (`tipo(escopo): descrição`), com corpo curto e testes executados em mudanças
  não triviais.

## Validação

O Flatpak `com.rtosta.zapzap` é o ambiente oficial. Não crie `.venv`/`venv`,
não instale PyQt6 no host e não trate a ausência de PyQt6 no Python do host
como dependência faltando. Se não puder rodar algo no Flatpak, diga qual
validação ficou de fora e por quê.

```bash
flatpak_python() {
  flatpak run \
    --filesystem="$PWD" \
    --command=python3 \
    --env=PYTHONPATH="$PWD:$PWD/tests" \
    --env=LC_ALL=C.UTF-8 \
    com.rtosta.zapzap "$@"
}

flatpak_python -m unittest discover -s tests -q
flatpak_python tests/check_unused_code.py --packages-only
flatpak_python tests/test_documentation_structure.py -v
flatpak_python -m compileall -q zapzap tests tools run.py
git diff --check
```

Validadores de tradução, AppStream e empacotamento estão em
`docs/maintenance.md`.
