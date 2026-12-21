# Manutenção: changelog, versão, documentação e release

Regras do ciclo de entrega. Procedimentos de cada área de código estão em
[`areas/`](README.md#áreas).

## Antes de alterar

1. Leia a [área](README.md#áreas) que a tarefa toca e, se mexer no DOM do
   WhatsApp, a [fronteira](whatsapp-boundary.md).
2. `git status --short`: preserve alterações que não são suas.
3. Ache a fonte de verdade, os consumidores e os testes existentes; anote
   chave, padrão, tipo e inversões legadas de qualquer valor persistido.
4. Se tocar integração de sistema, considere Flatpak, Linux nativo, Windows e
   macOS.

## Registro obrigatório de mudanças

`CHANGELOG.md` é a fonte de verdade do histórico. Toda mudança, inclusive
documentação, testes, refatoração, dependências, ferramentas, empacotamento e
workflows, entra na seção numérica marcada `In development` no mesmo commit.
Essa seção tem a versão de `zapzap.__version__` (sempre numérica) e acumula o
ciclo inteiro, sem incremento por commit.

Categorias: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`.
Entradas curtas, pelo efeito; para trabalho interno, o impacto em manutenção,
confiabilidade, desempenho ou entrega. Não copie o `git log`. A mensagem de
commit segue [COMMIT_CONVENTION.md](COMMIT_CONVENTION.md) e não substitui o
changelog.

## Ciclo de versão

1. **Desenvolvimento:** a próxima versão está em `zapzap.__version__` e na
   primeira seção do changelog, marcada `In development`, com link de
   comparação da última tag até `HEAD`.
2. **Fechamento:** troque só `In development` pela data real (`YYYY-MM-DD`) e
   faça o link terminar na tag a publicar.
3. **Tag, build e publicação** com a versão inalterada; não abra a próxima
   antes, ou os artefatos declaram a versão errada.
4. **Próximo ciclo:** novo commit com a versão seguinte, nova seção
   `In development` e link da última tag até `HEAD`.

A versão seguinte deriva da última tag estável realmente publicada (só tags
numéricas; ignore drafts, prereleases e versões vistas só em documentos):
`7.5` vira `7.5.1`, `7.5.1` vira `7.5.2`. Minor ou major diferente só com a
versão informada pelo mantenedor; o lado esquerdo do link continua sendo a
última tag publicada. Na dúvida sobre as tags locais, confirme antes de editar.

O bloco `<releases>` de `share/metainfo/com.rtosta.zapzap.appdata.xml` serve
só ao Flathub: atualize-o à mão na release do Flatpak com um resumo para o
usuário; versões em desenvolvimento não entram.

## Contrato de documentação

Mudança estrutural atualiza a documentação no mesmo commit: pacote, feature,
página, teste, ferramenta, formato de pacote ou workflow adicionado, removido
ou movido; responsabilidade trocada entre camadas; bootstrap, persistência,
diretórios de dados ou release alterados.

| Mudou | Atualize |
|---|---|
| camadas, bootstrap, pacotes | `architecture.md` |
| invariante, armadilha ou decisão de uma área | `areas/<área>.md` |
| canal ou seletor do WhatsApp Web | `whatsapp-boundary.md` |
| teste, fixture ou comando | `testing.md` e a seção de testes da área |
| roteiro que só se valida à mão | `manual-checks.md` |
| ferramenta, formato, workflow, release | este arquivo |
| documento criado ou removido | `README.md` |
| contrato geral para agentes | `AGENTS.md` |

Escreva o que o código não mostra (invariantes, armadilhas, decisões e o
porquê) e cada regra num único lugar, com links. Não descreva método a método.
`tests/test_documentation_structure.py` confere os inventários marcados, os
links relativos entre documentos e o ciclo de versão; mudanças semânticas
continuam exigindo revisão.

## Traduções

Com GNU gettext, para cada catálogo alterado:

```bash
msgattrib --untranslated --no-obsolete po/pt_BR.po
msgattrib --only-fuzzy --no-obsolete po/pt_BR.po
msgfmt --check --check-format --statistics -o /tmp/zapzap.mo po/pt_BR.po
```

Preserve placeholders, URLs e atalhos e gere os `.mo` distribuídos.

Os catálogos guardam só textos que ainda existem no código:
`test_translations.CatalogOrphanTests` falha com qualquer `msgid` ativo que
não seja literal de string em `zapzap/`. A conferência é por literal, não por
`xgettext`, porque textos em f-string (`f"{_('English')} - ..."`) e buscas
dinâmicas (`_(label)`) não são extraídos e continuam em uso. Ao remover uma
opção, apague as entradas dela de todos os `.po` e do `.pot` em vez de deixar
o `msgmerge` acumulá-las como `#~`.

## Empacotamento e release

`pyproject.toml` define metadados, dependências, entry point e pacotes;
`tools/com.rtosta.zapzap.yaml` é o manifesto Flatpak; os demais formatos ficam
em `.github/packaging/`. Antes de uma release, feche o changelog, confira
desktop/ícone, catálogos compilados, XML/AppStream e manifesto Flatpak (avisos
do Flathub bloqueiam a publicação).

- **AppImage:** `quick-sharun` recebe o nome final por `OUTNAME`; não renomeie
  depois, ou o `.zsync` aponta para o nome antigo e o atualizador recebe 404.
  FFmpeg e Qt WebEngine vêm na mesma transação dos repositórios oficiais do
  Arch (nunca `ffmpeg-mini`), e `ldd` precisa falhar antes da coleta se faltar
  biblioteca. O script valida `.pak`, snapshot V8, locale `en-US` e helper e
  grava na `.env` os três `QTWEBENGINE_*` relativos a `${SHARUN_DIR}`, nunca o
  ponto de montagem nem recursos do host. Valide o AppDir extraído, também
  depois de movê-lo, em x86_64 e aarch64.
- **macOS:** `build-native.sh` compila `macos_notifications.m` (deployment
  target 12.0, warnings como erro) e `build.sh` passa `ZapZap.spec` ao
  PyInstaller. `build-icon.sh` renderiza `share/icons/com.rtosta.zapzap.svg`
  com QtSvg num iconset e gera o `.icns` com `iconutil`. O spec deriva
  caminhos do checkout, exige a dylib e o `.icns`, declara
  `INSendMessageIntent` e as descrições de uso de microfone e câmera, sem as
  quais o macOS nega a captura sem perguntar. Cada arquitetura compila no runner nativo, sem
  bibliotecas pré-compiladas ou caminhos de `/Applications`. O backend Qt
  continua padrão; nunca ative o opt-in nativo num build.
- **Windows:** matriz nativa `x86_64`/`arm64`; runner, `setup-python`,
  argumento de `build.ps1` e sufixo do artefato precisam coincidir, e o script
  falha antes do PyInstaller se o Python for de outra arquitetura. O runner
  `windows-11-arm` ainda é prévia: confirme o build ARM64 a cada release.
- Dicionários não são embarcados em nenhum formato oficial (ver
  [dicionários](areas/dictionaries.md)).

Ferramentas em `tools/` (os subdiretórios `memory/` e
`clipboard_diagnostics/` ficam fora do inventário):

<!-- structure-check:tools:start -->
- `com.rtosta.zapzap.yaml`
- `flatpak_runner.py`
- `translation_manager.py`
- `webengine_ab.py`
- `whatsapp_smoke.py`
<!-- structure-check:tools:end -->

Formatos mantidos:

<!-- structure-check:packaging:start -->
- `appimage`
- `common`
- `deb`
- `macos`
- `python`
- `rpm`
- `snap`
- `windows`
<!-- structure-check:packaging:end -->

Workflows mantidos:

<!-- structure-check:workflows:start -->
- `build-appimage.yml`
- `build-copr.yml`
- `build-deb.yml`
- `build-macos.yml`
- `build-python.yml`
- `build-rpm.yml`
- `build-snap.yml`
- `build-windows.yml`
- `quality.yml`
- `release-candidate.yml`
- `release-deploy.yml`
<!-- structure-check:workflows:end -->

## Checklist de entrega

- [ ] valores persistidos preservados ou migrados;
- [ ] estados vazios, erro, cancelamento e encerramento considerados;
- [ ] acessibilidade, tema e traduções revisados;
- [ ] plataformas e backends irmãos auditados;
- [ ] teste cobre a regressão; validações do `AGENTS.md` passam;
- [ ] `CHANGELOG.md` e documentação atualizados;
- [ ] validação gráfica real feita quando `offscreen` não basta.
