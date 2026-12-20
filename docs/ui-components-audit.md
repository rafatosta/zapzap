# Auditoria dos componentes de interface (dez/2026)

Auditoria só de leitura de `zapzap/ui/primitives/`, `zapzap/ui/components/`
e de onde as features os criam. A biblioteca própria de componentes é
intencional e fica: as propostas mudam como cada componente se monta, não
trocam a biblioteca. Nenhum código foi alterado; as correções e os testes
ficam para uma etapa única depois.

## Estado

Os itens 1 a 6 foram aplicados em 20/12/2026; 7 a 11 seguem pendentes.
Depois deles, as onze páginas de Configurações são criadas em ~280 ms com
1.084 widgets (eram ~500 ms e 1.182) e o cinza de um avatar leva 0,16 ms
(eram 44 ms). Telas de Configurações, cartão de conta e barra lateral foram
comparadas pixel a pixel com a versão anterior em `offscreen`: ficaram iguais,
salvo o que está abaixo.

- O cinza usa `Format_Grayscale8` (luminância do Qt), um pouco mais claro que
  `qGray` em cores saturadas.
- Regras de folhas de features que o QSS próprio dos primitivos anulava
  passaram a valer: mensagens de erro em vermelho (`SendMessageError`,
  `AccountNameValidationError`), destaque do retorno do seletor de idiomas,
  texto vermelho nas caixas de aviso, cor do contador e do subtítulo do grid
  e passo ativo do assistente inicial. As que mudariam tamanho ou o visual
  dos botões (`font-size` de títulos, botões de doar e sair das
  Configurações, "manter ícone atual") foram removidas, para manter a
  aparência de hoje.
- O painel flutuante continua criado na inicialização (sua posição e
  visibilidade dependem de estado já montado); só deixou de reconstruir as
  linhas enquanto está desligado e oculto. A barra lateral manteve o
  `BrowserSidebarButton`, agora sem folha própria.

## Como foi medido

PyQt6 6.x em venv do container, `QT_QPA_PLATFORM=offscreen`, com o
`ThemeManager` já criado. "Criar" é o construtor; "mostrar" é o primeiro
`show()` com o polimento de estilo. Os tempos são médias de 150 a 400
instâncias e se repetiram em duas rodadas; o RSS por instância é ruidoso e
serve só como ordem de grandeza. `offscreen` não prova aparência nem foco.

| Medição | Hoje | Alternativa | Ganho |
|---|---|---|---|
| `UserIcon.grayscale_icon`, foto 256 px | 43 ms | `Grayscale8` + `QPainter` | 0,14 ms (~300×) |
| `Label` (QSS próprio), criar + mostrar | 0,24 ms | `QLabel` + propriedade no QSS global | 0,10 ms |
| `ComboBox` (2 QSS próprios), criar + mostrar | 2,1 ms | `QComboBox` + regras no QSS global | 0,5 ms |
| `SettingsSwitchRow` | 5 widgets, 0,45 ms | sem o `QWidget` da coluna de texto | 4 widgets |
| `SettingsSelectRow` | 14 widgets, 2,1 ms | quase tudo vem do `ComboBox` | ver linha acima |
| `BrowserPageButton`, entrar + sair com o mouse | 0,08 ms (troca o QSS inteiro) | pseudo-estados `:hover`/`[selected]` | sem reparse |

As onze páginas de Configurações, abertas uma a uma, criam ~1.300 widgets
em ~500 ms no total (aparência 73 ms/209 widgets; performance 73 ms/210;
personalização avançada 85 ms/134). Entre eles há 363 `Label`, cada um com
folha de estilo própria, e 271 `QWidget` genéricos, dos quais cerca de 100
são colunas de texto das linhas. As páginas já são preguiçosas e destruídas
ao fechar Configurações, então o ganho aparece ao abrir cada página, não na
inicialização.

## Achados priorizados

Ganho e risco são estimativas. "Risco" é o de regressão visual ou de
comportamento ao corrigir.

### Alta prioridade

1. **Tons de cinza pixel a pixel em Python.**
   `zapzap/assets/icons/user_icon.py`, `UserIcon.grayscale_icon`, percorre
   256×256 pixels com `pixel()`/`setPixel()`: 40 a 45 ms por chamada, na
   thread da interface. Roda para cada conta desativada na barra lateral
   (com cache por botão), a cada abertura do menu da conta
   (`card_user.py`, `AccountContextMenu.set_account_enabled`) e em cada
   `CardUserView` desativado. Com `intensity` sempre 1,0, basta converter
   para `QImage.Format.Format_Grayscale8`, desenhar com `QPainter.setOpacity`
   e recortar pelo alfa original (`CompositionMode_DestinationIn`).
   Ganho: ~43 ms por avatar, cerca de 300×. Risco: baixo; comparar a imagem
   resultante com a atual num teste de pixels.

2. **Folha de estilo por instância em todos os primitivos.**
   `Label`, `Button`, `LineEdit`, `TextEdit`, `ComboBox`, `RadioButton`,
   `CloseButton`, `NavigationItem`, `SettingsDivider`, `SettingsCard`,
   `SettingsSubgroup`, `SettingsRadioGroup`, `SettingsBadge`,
   `SettingsInfoBox` e `BrowserSidebarButton` chamam `setStyleSheet` no
   construtor com um texto que é igual em todas as instâncias. Como o app já
   tem um QSS global (`ThemeStylesheet.get_global_components_stylesheet`),
   cada widget com folha própria ganha um estilo e um cascade próprios.
   Proposta: mover essas regras para o QSS global, com seletores por classe
   ou `objectName` e as variantes por propriedade dinâmica
   (`QLabel[variant="row_title"]`, `QPushButton[variant="danger"]`). Os
   tamanhos de fonte saem do QSS e ficam no `QFont`, como o `AGENTS.md` já
   pede.
   Ganho medido: `Label` 2,4× mais rápido, `ComboBox` 4×; nas páginas de
   Configurações, cerca de 75 ms dos ~500 ms. Risco: médio. A ordem de
   precedência muda (folha do próprio widget vence a dos ancestrais), então
   é preciso conferir cada tela numa sessão gráfica real.

3. **`ComboBox` aplica as regras do popup duas vezes.**
   `zapzap/ui/primitives/combo_box.py`: `STYLE` já contém
   `QComboBox QAbstractItemView` e `::item`, e `POPUP_STYLE` repete as
   mesmas regras na view. É o primitivo mais caro (1,6 ms só no
   construtor, contra 0,36 ms do `QComboBox`). Remover a duplicata já
   ajuda antes mesmo do item 2. Ganho: ~1 ms por combo, 15 combos nas
   Configurações. Risco: baixo.

4. **Regras de QSS que nunca valem.**
   - `BrowserGridView.STYLE` estiliza `QLabel#BrowserGridTitle`,
     `#BrowserGridSubtitle`, `#BrowserGridEmptyState` e `#AccountCardUnread`,
     mas esses rótulos são `Label`, cuja folha própria sempre vence a do
     ancestral em `color` e `font-size`. A cor de destaque do contador e os
     tamanhos de título e subtítulo nunca se aplicam.
   - `AccountCard` usa as variantes `"subtitle"` e `"small"`, que não existem
     em `Label`; caem em `"body"` sem aviso.
   - `SettingsRadioGroup._refresh_button_positions` grava `first`/`last` e
     repole cada `RadioButton` a cada inserção, mas nenhum QSS usa
     `[first]` ou `[last]`.
   - `SettingsBadge` herda de `Label`: o construtor da base aplica uma folha
     que a subclasse troca logo depois, e o `changeEvent` de `Label`
     reaplica a folha de `Label` quando o badge é desativado, apagando a
     aparência de badge.
   Ganho: comportamento correto e menos polimento. Risco: baixo, mas o item
   corrigido muda a aparência (o contador do grid passa a ter a cor
   pretendida).

### Média prioridade

5. **Widgets criados na inicialização para recursos desligados.**
   `MainWindowController` cria o `FloatingMonitoringPanel` (19 widgets,
   ~7 ms) e o `BrowserController` cria o `IntegratedAccountSelector` e o
   `UpdateAvailablePopover` (11 widgets, ~11 ms), embora o painel e o
   seletor venham desligados por padrão e o popover só sirva quando há
   atualização. Pior: o painel e o seletor são reconstruídos a cada
   `accounts_changed` e `currentChanged`, chamando `UserIcon.get_icon` para
   cada conta (decodifica SVG ou PNG, ~0,5 ms por conta) mesmo invisíveis.
   O `DownloadsPopover` e o `DownloadsWindow` (~8 ms juntos) também nascem
   na inicialização. Proposta: criar sob demanda e só sincronizar contas
   quando o recurso estiver ligado. Ganho: ~25 ms e 50 widgets na
   inicialização, mais o trabalho por troca de conta. Risco: médio; os
   sinais conectados no construtor e o estado lembrado (posição do painel)
   precisam ir para o ponto de criação.

6. **Containers intermediários que só seguram um layout.**
   - `_BaseRow` (`settings_rows.py`) cria um `QWidget` `text_col` só para
     pôr título e descrição numa coluna; um `QVBoxLayout` aninhado com
     `addLayout` faz o mesmo. São ~100 widgets nas Configurações.
   - `SettingsSwitchGroup.rows_container`, `CardUserView` (`identity`),
     `AccountContextMenu` (`identity`) e `UpdateAvailablePopover`
     (`details`, `text`) repetem o padrão.
   - `SettingsCard.add_subrow` cria um `SettingsSubgroup` (um `QFrame` com
     QSS próprio) para uma única linha; um `setContentsMargins` com o recuo
     na própria linha bastaria.
   - `BrowserSidebar.settings_buttons_layout` é um `QFrame` (o nome diz
     layout) que só envolve um `QVBoxLayout`; um `QSpacerItem(20, 473)` com
     altura fixa herdada do Designer está dentro dele.
   Ganho: ~1 widget por linha, menos eventos de layout e de polimento.
   Risco: baixo, exceto onde o widget é movido entre posições do grid
   (`CardUserView.actions`), que deve continuar widget.

7. **Casca de diálogo sem moldura repetida em cinco lugares.**
   `EditAccountDialog`, `DictionaryManagerDialog`,
   `SpellcheckLanguagePickerDialog`, `SendMessageToNumberDialog` e
   `InitialSetup` (`features/initial_setup/view.py`) montam cada um a mesma
   estrutura: margem externa, `window_frame`, `QGraphicsDropShadowEffect`,
   cabeçalho com título e `CloseButton`, conteúdo e rodapé, cada um com seu
   `_apply_style`. `DictionaryManagerDialog._search_key` e
   `SpellcheckLanguagePickerDialog._search_key` são a mesma função;
   `card_user._divider` e `edit_account_dialog._divider` reimplementam o
   `SettingsDivider`. Proposta: um componente `FramelessDialog` em
   `ui.components` com cabeçalho, conteúdo e rodapé, e um utilitário único
   de busca sem acentos. Ganho: algumas centenas de linhas e um único lugar
   para corrigir sombra e arraste. Risco: médio; os diálogos têm tab order e
   arraste próprios.

8. **`BrowserPageButton` troca a folha de estilo inteira a cada hover.**
   `browser_page_button.py` tem quatro `STYLE_*` quase iguais e chama
   `setStyleSheet` em `enterEvent`, `leaveEvent`, `mousePressEvent` e
   `mouseReleaseEvent`. Uma única folha com `:hover`, `:pressed` e
   `[selected="true"]` (repolindo só na seleção) faz o mesmo; a cor de fundo
   do indicador pode vir de `underMouse()`/`isDown()` no `paintEvent`. Além
   disso, `paintEvent` lê `SettingsManager.get(f"{id}/notification")`
   (`QSettings`) a cada pintura via `indicator_state`. Ganho: pequeno por
   evento, mas é o widget mais repintado da janela. Risco: baixo.

### Baixa prioridade

9. **Subclasses que só definem `objectName`.** `SettingsToggleSwitch` e
   `SettingsComboBox` existem só para mudar o `objectName`, que nenhum QSS
   nem teste usa. O mesmo vale para `SettingsRowTitle`, `SettingsPageTitle`,
   `SettingsSectionTitle`, `SettingsSubgroupTitle`, `ZapCheckBox` e
   `ZapZapComboBoxPopup`. Podem sair, ou passar a ser usados pelo QSS global
   do item 2.

10. **API de variantes sem uso.** `CheckBox` tem 404 linhas para cinco
    instâncias; `CheckBoxSize.LARGE` e `CheckBoxTone.NEUTRAL` não são usados.
    `SegmentedControl` oferece três tamanhos e quatro raios, e todo uso é
    `MEDIUM`/`LARGE`. `Label` tem as variantes `"description"` e
    `"section_description"` com estilo idêntico a `"row_description"`.
    `Button` reaplica o estilo em toda troca de tema, mas a variante
    `default` só usa `palette(...)`, que o Qt já atualiza. Manter a API é
    escolha de biblioteca; o ponto é não crescer mais sem uso.

11. **Redundâncias pequenas.** `SettingsPage`, `SettingsSection` e
    `_BaseRow` chamam `setWordWrap(True)` em rótulos cujas variantes já
    ligam a quebra; `SettingsBadge._apply_font` repete o que `Label` já faz;
    cada `SettingsPage` cria uma `SettingsRestartBar` escondida, que poucas
    páginas usam; `AccountCard.update_from_button` reescala o avatar a cada
    `resizeEvent`; `BrowserGridView.render_accounts` e
    `_DownloadsListMixin._populate_rows` destroem e recriam todas as linhas
    a cada mudança, enquanto o painel flutuante já reaproveita as suas por
    `account_id`.

## Ordem sugerida

1. Item 1 (cinza) e item 3 (combo): locais, baratos e com teste simples.
2. Item 4 (regras mortas e bug do badge), junto com testes de aparência.
3. Item 2 (QSS global), por primitivo, começando por `Label` e `ComboBox`,
   com validação visual de cada tela em sessão gráfica real.
4. Itens 5 e 6 (criação sob demanda e containers).
5. Itens 7 e 8, depois os de baixa prioridade.
