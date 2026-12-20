# Guia para agentes de manutenção

ZapZap é um app desktop PyQt6 que hospeda o WhatsApp Web em perfis
QtWebEngine isolados, um por conta. Este arquivo basta para começar; leia os
outros documentos só quando a tarefa tocar o assunto deles (tabela abaixo).

## Mapa do código

| Caminho | Conteúdo |
|---|---|
| `zapzap/app/` | bootstrap, `SingleApplication`, janela principal |
| `zapzap/features/browser/shell/` | registro de contas, sidebar, grade |
| `zapzap/features/browser/web/` | `WebView`, `PageController`, scripts JS injetados (fronteira com o WhatsApp Web) |
| `zapzap/features/<feature>/` | notificações, downloads, configurações, dicionários, tray etc. |
| `zapzap/core/` | configuração tipada, ambiente, tema, i18n, diagnóstico |
| `zapzap/ui/primitives/`, `zapzap/ui/components/` | controles básicos e composições visuais reutilizáveis |
| `tests/` | suíte `unittest`; um `test_*.py` por área |

## Leitura sob demanda

| Se a tarefa envolve | Leia |
|---|---|
| estrutura, camadas, ciclo de vida, contas | `docs/architecture.md` (seção da área) |
| procedimento de uma área, invariantes, empacotamento | `docs/maintenance.md` (seção da área) |
| testes, isolamento Qt, comandos de validação | `docs/testing.md` |
| mensagem de commit | `docs/COMMIT_CONVENTION.md` |
| índice dos documentos e regras de atualização | `docs/README.md` |
| comunicação com o WhatsApp Web, desempenho, plano de refatoração | `docs/architecture-review.md` |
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
- Mantenha `zapzap.__version__` numérica e igual à versão em desenvolvimento.
  Ao abrir o ciclo seguinte, derive-a da última tag estável (`X.Y` vira
  `X.Y.1`; `X.Y.Z` vira `X.Y.(Z+1)`). Saltos minor ou major exigem versão
  informada pelo mantenedor.
- Mudança estrutural (pacote, feature, teste, script, workflow) atualiza no
  mesmo commit a documentação e os inventários marcados, que
  `tests/test_documentation_structure.py` confere.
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
