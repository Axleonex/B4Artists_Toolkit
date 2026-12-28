"""Rig Preparation strings in the six optional BoneCraft interface languages."""

_LANGS = ("es", "pt", "fr", "ja", "ko", "zh")
_TEXT = {
    "Unlock Object Modes": ("Desbloquear modos de objeto", "Desbloquear modos de objeto",
        "Déverrouiller les modes objet", "オブジェクトモードのロック解除", "오브젝트 모드 잠금 해제", "解锁物体模式"),
    "Lock Object Modes": ("Bloquear modos de objeto", "Bloquear modos de objeto",
        "Verrouiller les modes objet", "オブジェクトモードをロック", "오브젝트 모드 잠금", "锁定物体模式"),
    "Rig Preparation": ("Preparar rig", "Preparar rig", "Préparer le rig", "リグの準備", "리그 준비", "绑定准备"),
    "Character": ("Personaje", "Personagem", "Personnage", "キャラクター", "캐릭터", "角色"),
    "Motion rig": ("Rig de movimiento", "Rig de movimento", "Rig de mouvement", "モーション元", "모션 리그", "动作骨架"),
    "Source bone": ("Hueso de origen", "Osso de origem", "Os source", "元のボーン", "원본 본", "源骨骼"),
    "Match Bones": ("Emparejar huesos", "Associar ossos", "Associer les os", "ボーンを対応付け", "본 연결", "匹配骨骼"),
    "Ambiguous": ("Varias opciones", "Várias opções", "Plusieurs choix", "複数候補", "후보 여러 개", "多个候选"),
    "Missing": ("Falta", "Ausente", "Manquant", "未設定", "누락", "缺失"),
    "Duplicate": ("Duplicado", "Duplicado", "Doublon", "重複", "중복", "重复"),
    "Skip": ("Omitir", "Ignorar", "Ignorer", "スキップ", "건너뛰기", "跳过"),
    "Skip Missing": ("Omitir sin asignar", "Ignorar ausentes", "Ignorer les absents", "候補なしを除外", "누락 건너뛰기", "跳过缺失项"),
    "Review {n} of {total} bones": ("Revisar {n} de {total} huesos", "Revisar {n} de {total} ossos",
        "{n} os à vérifier sur {total}", "{total}本中{n}本を確認", "본 {total}개 중 {n}개 확인 필요", "共 {total} 根，需检查 {n} 根"),
    "{n} mapped, {skip} skipped": ("{n} asignados, {skip} omitidos", "{n} associados, {skip} ignorados",
        "{n} associés, {skip} ignorés", "対応 {n}本、除外 {skip}本", "연결 {n}개, 제외 {skip}개", "匹配 {n} 根，跳过 {skip} 根"),
    "Created {name}": ("Se creó {name}", "{name} criado", "Création de {name}", "{name} を作成しました", "{name} 생성됨", "已创建 {name}"),
    "Select Copy": ("Seleccionar copia", "Selecionar cópia", "Sélectionner la copie", "コピーを選択", "복사본 선택", "选择副本"),
    "Create Deform Copy": ("Crear copia deformante", "Criar cópia de deformação", "Copier les os de déformation",
        "変形用コピーを作成", "변형 복사본 생성", "创建变形副本"),
    "Preview Pose": ("Previsualizar pose", "Ver pose", "Aperçu de pose", "ポーズをプレビュー", "포즈 미리보기", "预览姿势"),
    "Bake Mapped Motion": ("Hornear movimiento", "Gravar movimento mapeado", "Précalculer le mouvement",
        "動きをベイク", "연결된 모션 베이크", "烘焙映射动作"),
    "Bake motion": ("Hornear movimiento", "Gravar movimento", "Précalculer le mouvement", "動きをベイク", "모션 베이크", "烘焙动作"),
    "Copy meshes": ("Copiar mallas", "Copiar malhas", "Copier les maillages", "メッシュをコピー", "메시 복사", "复制网格"),
    "Facing": ("Orientación", "Direção", "Orientation", "向き", "방향", "朝向"),
    "Facing correction": ("Ajuste de orientación", "Ajuste de direção", "Corriger l’orientation", "向きの補正", "방향 보정", "朝向修正"),
    "Arm correction": ("Ajuste de brazos", "Ajuste dos braços", "Correction des bras", "腕の補正", "팔 보정", "手臂修正"),
    "Manual": ("Manual", "Manual", "Manuel", "手動", "수동", "手动"),
    "Options": ("Opciones", "Opções", "Options", "オプション", "옵션", "选项"),
    "Select a character rig in Object Mode.": ("Selecciona el rig en modo Objeto.", "Selecione o rig no modo Objeto.",
        "Sélectionnez le rig en mode Objet.", "オブジェクトモードでリグを選択してください。", "오브젝트 모드에서 리그를 선택하세요.", "请在物体模式下选择角色骨架。"),
    "Create a deform copy first.": ("Crea primero una copia deformante.", "Crie uma cópia de deformação primeiro.",
        "Créez une copie de déformation.", "先に変形用コピーを作成してください。", "변형 복사본을 먼저 만드세요.", "请先创建变形副本。"),
    "Select the generated Rigify rig.": ("Selecciona el rig generado por Rigify.", "Selecione o rig gerado pelo Rigify.",
        "Sélectionnez le rig généré par Rigify.", "Rigifyで生成したリグを選択してください。", "Rigify로 생성한 리그를 선택하세요.", "请选择 Rigify 生成的骨架。"),
    "Enable Deform on the skin bones.": ("Activa Deformar en los huesos de la piel.", "Ative Deformar nos ossos da pele.",
        "Activez Déformer sur les os de la peau.", "スキン用ボーンの変形を有効にしてください。", "스킨 본의 변형을 켜세요.", "请启用蒙皮骨骼的变形选项。"),
    "Choose a different motion rig in this view layer.": ("Elige otro rig de movimiento de esta capa.", "Escolha outro rig de movimento nesta camada.",
        "Choisissez un autre rig de ce calque.", "このビューレイヤー内の別のリグを指定してください。", "이 뷰 레이어에서 다른 모션 리그를 선택하세요.", "请在当前视图层选择另一个动作骨架。"),
    "Match bones first.": ("Empareja los huesos primero.", "Associe os ossos primeiro.", "Associez d’abord les os.",
        "先にボーンを対応付けてください。", "먼저 본을 연결하세요.", "请先匹配骨骼。"),
    "No missing bones.": ("No faltan huesos.", "Nenhum osso ausente.", "Aucun os manquant.", "不足はありません。", "누락된 본이 없습니다.", "没有缺失的骨骼。"),
    "Resolve or skip unmatched bones and keep at least one match.": (
        "Corrige u omite los huesos sin pareja. Conserva al menos un par.",
        "Corrija ou ignore ossos sem par. Mantenha pelo menos um par.",
        "Corrigez ou ignorez les os sans paire. Gardez au moins une paire.",
        "未対応のボーンを修正または除外し、最低1組を残してください。",
        "미연결 본을 수정하거나 건너뛰고 한 쌍 이상 유지하세요.", "请修正或跳过未匹配的骨骼，至少保留一对。"),
    "Match deform bones and keep your corrections for this rig pair": (
        "Empareja los huesos de deformación y conserva los ajustes de estos rigs",
        "Associa ossos de deformação e mantém as correções deste par",
        "Associe les os de déformation et conserve vos corrections pour cette paire",
        "変形ボーンを対応付け、このリグの組み合わせの修正を保持します", "변형 본을 연결하고 이 리그 쌍의 수정을 유지합니다", "匹配变形骨骼并保留此骨架组合的修正"),
    "Skip bones without candidates and keep ambiguous matches open for review": (
        "Omite los huesos sin candidatos y deja las dudas para revisión",
        "Ignora ossos sem candidatos e mantém as dúvidas para revisão",
        "Ignore les os sans candidat et conserve les choix ambigus à vérifier",
        "候補のないボーンを除外し、複数候補は確認用に残します", "후보가 없는 본만 건너뜁니다", "跳过没有候选项的骨骼，保留多选项供检查"),
    "Select the latest deform skeleton and its meshes together for export": (
        "Selecciona la última copia y sus mallas para exportar", "Seleciona a última cópia e suas malhas para exportar",
        "Sélectionne la dernière copie et ses maillages à exporter", "最新の変形用リグとメッシュを書き出し用に選択します",
        "내보낼 최신 복사본과 메시를 선택합니다", "选择最新的变形骨架及其网格以导出"),
    "Copy the active rig and its skinned meshes without controls. Bake its own motion in Adjust Last Operation": (
        "Copia el rig y sus mallas sin controles. Hornea el movimiento en Ajustar última operación",
        "Copia o rig e as malhas sem controles. Grave o movimento em Ajustar última operação",
        "Copie le rig et ses maillages sans contrôles. Précalculez le mouvement dans la dernière opération",
        "コントロールを除きリグとメッシュを複製します。最後の操作を調整で動きをベイクできます",
        "컨트롤 없이 리그와 메시를 복사합니다. 마지막 작업 조정에서 모션을 베이크하세요", "复制骨架与蒙皮网格，移除控制器。在调整上一步操作中烘焙自身动作"),
    "Create a stick skeleton at this frame with rest angles corrected. Undo to remove it": (
        "Muestra el esqueleto corregido en este fotograma. Deshaz para quitarlo",
        "Mostra o esqueleto corrigido neste quadro. Desfaça para remover",
        "Affiche le squelette corrigé à cette image. Annulez pour le retirer",
        "現在のフレームに補正後の棒状リグを作成します。元に戻すと消えます",
        "현재 프레임에 보정된 막대 뼈대를 만듭니다. 실행 취소로 제거하세요", "在当前帧创建校准后的线状骨架。撤销即可移除"),
    "Transfer motion onto a new deform copy over the motion rig's action or the scene range": (
        "Transfiere la acción o el rango de la escena a una copia deformante",
        "Transfere a ação ou o intervalo da cena para uma cópia de deformação",
        "Transfère l’action ou la plage de la scène sur une copie de déformation",
        "アクションまたはシーンの範囲の動きを変形用コピーに転送します",
        "액션 또는 장면 범위의 모션을 새 변형 복사본으로 옮깁니다", "将动作或场景帧范围内的运动转移到新变形副本"),
}


def strings(language):
    if language not in _LANGS:
        return {}
    index = _LANGS.index(language)
    return {key: values[index] for key, values in _TEXT.items()}
