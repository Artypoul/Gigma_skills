# Design-system audit

Inventory: token sources (colors, spacing, size, radius, elevation, typography, motion, z-index, breakpoints); component variants, slots/snippets, styles, themes. Map usage -> source -> variant -> consumer. Сверить canonical tokens and component library before inventing CSS. 
Check: одинаковая семантика — единый вариант; одинаковые поверхности и controls имеют consistent states; semantic colors and contrast in dark/light; focus visible, disabled not solely color; icons align, labels/accessibility; responsive rules consistent; loading/empty/error variants; reduced motion.
Не объединять элементы с разной семантикой только ради одинаковых px. Не заменять настоящий reusable component дублированной разметкой. Local anomaly может быть намеренным compact variant. Прежде чем менять token — оценить impact graph, референсы и migration. 
Исправить сначала token misuse, затем variant API, then page-specific exceptions; проверять snapshots и interaction for all consumers. Если эталона нет, формировать рекомендацию, не навязывать стили бренда. 
