"""The same colours and role names are used in the diagram and the live experiment."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QWidget

from .art import render
from .theme import button, card, label, row, vbox

ACTORS = {
    "original": ("目标 Agent", "#7253CE", "#F4F0FF"),
    "basic": ("影子 A", "#285DEC", "#EFF5FF"),
    "review": ("影子 B", "#087E72", "#EAF9F5"),
    "plain": ("无技能对照", "#687B96", "#F2F5F9"),
}
SUBJECTS = {"tide": "潮位分区", "flag": "旗语译码", "buoy": "浮标统计"}

DECISIONS = {
    "候选未答对当前开发题。": "试用新 Skill 后，这道题的回答与目标不同。",
    "候选通过当前题。": "试用新 Skill 后，这道题的回答与目标一致。",
    "候选通过当前题，未触发回退条件。": "回答与目标一致，也没有触发回退条件。",
    "已通过功能项出现退化，开发题总分未增加。": "新 Skill 在原先通过的旧题上失分，总分也没有提高。",
    "模型保留原有笔记。": "影子没有改写原来的 Skill。",
}


def portrait(role, size=48):
    """A small teacher, writer or reviewer, drawn at the native display scale."""
    _, ink, light = ACTORS[role]
    hat = """<path d="M21 16v12q15 8 30 0V16" fill="#493397"/>
    <path d="M7 15 36 4 65 15 36 26Z" fill="#7856D6"/>
    <path d="M36 14 58 18V30" stroke="#F6B63A" stroke-width="2.8" stroke-linecap="round" fill="none"/>
    <circle cx="58" cy="30" r="3.3" fill="#FFCA5C"/>"""
    pen = """<g transform="rotate(38 57 51)">
    <rect x="53" y="35" width="9" height="28" rx="2" fill="#FFAD2B" stroke="white" stroke-width="2"/>
    <path d="M53 42H62M53 59H62" stroke="white" stroke-width="2"/>
    <path d="M53 62 57.5 69 62 62Z" fill="#283D72"/></g>"""
    check = """<circle cx="58" cy="54" r="12" fill="#07A88E" stroke="white" stroke-width="2.5"/>
    <path d="m52 54 4 4 8-9" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>"""
    antenna = f"""<path d="M36 24V14" stroke="{ink}" stroke-width="3"/>
    <circle cx="36" cy="12" r="4.5" fill="{ink}"/>"""
    body = f"""<ellipse cx="36" cy="63" rx="20" ry="3.5" fill="{ink}" opacity=".13"/>
    {antenna if role != "original" else ""}
    <rect x="7" y="33" width="58" height="15" rx="6" fill="{ink}"/>
    <rect x="13" y="21" width="46" height="37" rx="15" fill="white" stroke="{ink}" stroke-width="2.3"/>
    <rect x="18" y="29" width="36" height="22" rx="10" fill="{ink}"/>
    <g fill="white"><rect x="26" y="35" width="4.5" height="9" rx="2.25"/>
    <rect x="41.5" y="35" width="4.5" height="9" rx="2.25"/></g>
    <path d="M34 44q2 2.8 4 0" fill="none" stroke="{light}" stroke-width="1.5" stroke-linecap="round"/>
    {dict(original=hat, basic=pen, review=check).get(role, "")}"""
    face = label()
    face.setFixedSize(size, size)
    face.setPixmap(render(body, 72, 72, size, size))
    return face


def tint(role, text, size=15):
    obj = label(text, wrap=True)
    obj.setStyleSheet(f"font-size:{size}px; font-weight:600; color:{ACTORS[role][1]};")
    return obj


def pane(role, radius=12):
    panel = QFrame(objectName="actor")
    panel.setStyleSheet(f"QFrame#actor {{background:{ACTORS[role][2]};border-radius:{radius}px;}}")
    return panel


def overview(open_example):
    frame, box = card(20, 12)
    header = row()
    header.addWidget(label("影子 Agent 如何学习？", "section"))
    header.addStretch()
    demo = button("看一轮示例   →", open_example, "link")
    demo.setToolTip("逐步看一道题，示例不调用模型")
    header.addWidget(demo)
    box.addLayout(header)
    diagram = row(0)
    teacher = pane("original")
    left = vbox(teacher, 12, 4)
    left.setAlignment(Qt.AlignCenter)
    left.addWidget(portrait("original", 62), 0, Qt.AlignCenter)
    left.addWidget(tint("original", "目标 Agent", 17), 0, Qt.AlignCenter)
    caption = label("按原始规则作答", wrap=True)
    caption.setAlignment(Qt.AlignCenter)
    left.addWidget(caption)
    diagram.addWidget(teacher, 4)
    fork = QWidget()
    fork.setFixedWidth(122)
    arrows = vbox(fork)
    lines = """<g stroke="#9AABCB" stroke-width="1.7" stroke-linecap="round" fill="none">
    <path d="M0 82H36Q47 82 47 71V52Q47 41 58 41H118M47 71V112Q47 123 58 123H118"/>
    <path d="m112 35 6 6-6 6m0 70 6 6-6 6"/></g>
    <circle cx="16" cy="82" r="3" fill="#8065D3"/>"""
    mark = label()
    mark.setPixmap(render(lines, 122, 164, 122, 164))
    arrows.addWidget(mark, 0, Qt.AlignCenter)
    arrow_text = label("只传答案", "small")
    arrow_text.setStyleSheet("background:white;color:#526888;font-size:12px;")
    arrow_text.setAlignment(Qt.AlignCenter)
    arrow_text.setParent(fork)
    arrow_text.setGeometry(27, 69, 65, 24)
    fork.setFixedHeight(164)
    diagram.addWidget(fork, 0, Qt.AlignVCenter)
    shadows = vbox(None, 0, 10)
    for role, method, detail in (
        ("basic", "基础学习", "修改规则后重做当前题，答案和目标一致就采用。"),
        ("review", "带复查", "还会检查旧题。旧题有退步且总分没提高，就退回旧版。"),
    ):
        card_body = pane(role)
        strip = row(12)
        strip.setContentsMargins(13, 7, 13, 7)
        card_body.setLayout(strip)
        strip.addWidget(portrait(role, 50))
        desc = vbox(None, 0, 4)
        desc.addWidget(tint(role, f"{ACTORS[role][0]}   ·   {method}"))
        desc.addWidget(label(detail, wrap=True))
        strip.addLayout(desc, 1)
        shadows.addWidget(card_body, 1)
    diagram.addLayout(shadows, 9)
    box.addLayout(diagram)
    summary = label("两个影子分别从零编写解题规则（Skill）。学完后，目标、两个影子和没学过的模型用同一套新题比成绩。", "muted", True)
    box.addWidget(summary)
    return frame
