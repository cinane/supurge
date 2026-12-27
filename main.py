"""Süpürge - Windows disk temizleme uygulaması (PySide6)."""
import os
import sys
import time

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QLinearGradient, QPainter,
                           QPalette, QPen, QPixmap)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QProgressBar, QProxyStyle, QPushButton, QScrollArea,
                               QSizePolicy, QSpinBox, QStackedWidget, QStyle, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

import core
from core import fmt_size

ISSUE_URL = "https://github.com/cinane/supurge/issues/new?template=hata.yml"
GREEN, ORANGE, INK, MUTED = "#00a862", "#c2570c", "#1f2a27", "#5d6b66"

ICONS = {
    "home": "M3 11l9-8 9 8v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zM9 21v-6h6v6",
    "drive": "M5 5h14l3 9v5a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-5zM2 14h20M17 17h1",
    "large": "M3 6a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zM9 14h7M13 11l3 3-3 3",
    "dup": "M8 8h12v13H8zM16 8V3H4v13h4",
    "folder": "M14 3H5v18h14V8zM14 3v5h5M9 15h6M12 12l3 3-3 3",
    "rocket": "M5 15c-2 1-2 5-2 5s4 0 5-2M9 15l-3-3c2-6 6-9 14-9 0 8-3 12-9 14zM14.500 9.500h.01",
    "link": "M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1",
    "tools": "M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4M16 4v4M8 10v4M14 16v4",
    "clock": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
    "globe": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18",
    "layers": "M12 3l9 5-9 5-9-5zM3 12.500l9 5 9-5M3 17l9 5 9-5",
    "image": "M4 4h16v16H4zM4 17l5-5 4 4 3-3 4 4M15 8.500h.01",
    "alert": "M12 4l9 16H3zM12 10v4M12 17h.01",
    "file": "M14 3H6v18h12V7zM14 3v4h4M9 12h6M9 16h6",
    "down": "M12 4v11M7 11l5 5 5-5M4 20h16",
    "code": "M8 7l-5 5 5 5M16 7l5 5-5 5M13 5l-2 14",
    "trash": "M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6",
}


def icon(name, color=MUTED, size=22):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.700" stroke-linecap="round" '
           f'stroke-linejoin="round"><path d="{ICONS[name]}"/></svg>')
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


QSS = f"""
* {{ font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 14px; color: {INK}; }}
QMainWindow, #page, QScrollArea, #scroll {{ background: #ffffff; border: none; }}
#side {{ background: #f3f6f5; }}
#brand {{ font-size: 19px; font-weight: 700; padding: 6px 8px 14px 8px; }}
#nav {{ text-align: left; border: none; border-radius: 9px; padding: 0; background: transparent; }}
#nav:hover {{ background: #e8eeeb; }}
#nav:checked {{ background: #ffffff; border: 1px solid #dbe4e0; }}
#badge {{ background: {ORANGE}; color: white; border-radius: 8px; font-size: 11px; padding: 1px 6px; }}
#h1 {{ font-size: 23px; font-weight: 700; }}
#sub {{ color: {MUTED}; }}
#card {{ background: #f3f6f5; border-radius: 12px; }}
#tile {{ background: #f7f9f8; border: 1px solid #e3eae7; border-radius: 12px; }}
#tile[on="true"] {{ background: #ecf8f2; border: 1px solid #7fcfab; }}
#tile[usable="false"] QLabel {{ color: #7b8883; }}
#pill {{ font-weight: 700; color: {ORANGE}; }}
#small {{ font-size: 12px; color: {MUTED}; }}
#linkbtn {{ border: none; background: transparent; color: #007a47; padding: 2px 0; font-size: 12px; }}
#linkbtn:hover {{ text-decoration: underline; }}
QComboBox {{ border: 1px solid #c9d5d0; border-radius: 8px; padding: 7px 10px; background: white; min-width: 130px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
#cardTitle {{ font-size: 15px; font-weight: 600; }}
#big {{ font-size: 21px; font-weight: 700; color: {ORANGE}; }}
QPushButton {{ background: #ffffff; border: 1px solid #c9d5d0; border-radius: 8px; padding: 8px 14px; }}
QPushButton:hover {{ background: #f0f5f3; }}
QPushButton:focus {{ border: 2px solid {GREEN}; }}
QPushButton:disabled {{ color: #9aa6a1; background: #f3f5f4; border-color: #e2e8e5; }}
#primary {{ background: #007a47; color: white; border: 1px solid #007a47; font-weight: 600; }}
#primary:hover {{ background: #00693d; }}
#primary:disabled {{ background: #b9cfc5; border-color: #b9cfc5; color: white; }}
#hero {{ background: #007a47; color: white; border: none; border-radius: 20px;
         font-size: 18px; font-weight: 700; padding: 11px 40px; }}
#hero:hover {{ background: #00693d; }}
#hero:disabled {{ background: #b9cfc5; }}
QTreeWidget {{ border: 1px solid #dfe7e3; border-radius: 10px; background: white;
               alternate-background-color: #f8faf9; outline: none; }}
QTreeWidget::item {{ padding: 6px 2px; }}
QTreeWidget::item:selected {{ background: #dff3ea; color: {INK}; }}
QHeaderView::section {{ background: #f3f6f5; border: none; padding: 8px; color: {MUTED}; }}
QPlainTextEdit {{ border: 1px solid #c9d5d0; border-radius: 8px; padding: 6px; font-size: 12px;
                  font-family: Consolas, monospace; background: white; }}
QLineEdit, QSpinBox {{ border: 1px solid #c9d5d0; border-radius: 8px; padding: 7px; background: white; }}
QProgressBar {{ border: none; border-radius: 4px; background: #e3ebe7; max-height: 8px; }}
QProgressBar::chunk {{ background: {GREEN}; border-radius: 4px; }}
#status {{ background: #f3f6f5; border-top: 1px solid #dfe7e3; }}
QToolTip {{ background: white; color: {INK}; border: 1px solid #c9d5d0; }}
"""


class Style(QProxyStyle):
    """İşaret kutularını Windows'un açık/koyu temasından bağımsız, belirgin çizer."""

    BOXES = (QStyle.PE_IndicatorCheckBox, QStyle.PE_IndicatorItemViewItemCheck)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element not in self.BOXES:
            super().drawPrimitive(element, option, painter, widget)
            return
        r = QRectF(option.rect)
        s = min(r.width(), r.height(), 17) - 1.5
        r = QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s)
        on = bool(option.state & QStyle.State_On)
        live = bool(option.state & QStyle.State_Enabled)
        edge = QColor("#007a47" if on else "#6f7f79") if live else QColor("#b8c3be")
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(edge, 1.5))
        painter.setBrush(edge if on else QColor("white"))
        painter.drawRoundedRect(r, 3.5, 3.5)
        if on:
            painter.setPen(QPen(QColor("white"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPolyline([QPointF(r.x() + s * a, r.y() + s * b)
                                  for a, b in ((.24, .52), (.43, .71), (.77, .31))])
        if option.state & QStyle.State_HasFocus:
            painter.setPen(QPen(QColor(INK), 1, Qt.DotLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 4, 4)
        painter.restore()

    def pixelMetric(self, metric, option=None, widget=None):
        if metric in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight):
            return 18
        return super().pixelMetric(metric, option, widget)


class Job(QThread):
    progress = Signal(str, int)
    done = Signal(object)
    failed = Signal(str)
    stopped = Signal()

    def __init__(self, fn, args, parent):
        super().__init__(parent)
        self.fn, self.args = fn, args
        self.ctx = core.Ctx(lambda t, p: self.progress.emit(t, p))

    def run(self):
        name = self.fn.__name__
        core.log.info("Başladı: %s", name)
        try:
            core.com_init()
            res = self.fn(self.ctx, *self.args)
            if isinstance(res, dict):  # dosya adı yok, yalnızca sayılar
                core.log.info("Bitti: %s %s", name, {
                    k: len(v) if isinstance(v, list) else v for k, v in res.items()
                    if isinstance(v, (int, list))})
            else:
                core.log.info("Bitti: %s", name)
            self.done.emit(res)
        except core.Cancelled:
            core.log.info("İptal: %s", name)
            self.stopped.emit()
        except core.UserError as e:
            core.log.warning("%s: %s", name, e)
            self.failed.emit(str(e))
        except Exception as e:  # beklenmeyen hata uygulamayı kapatmasın
            core.log.exception("Beklenmeyen hata: %s", name)
            self.failed.emit(f"Beklenmeyen hata: {type(e).__name__}: {e}\n\n"
                             "Sol alttaki \"Hata bildir\" ile bize iletebilirsiniz.")


def label(text="", name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, slot, name=None):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: slot())
    return b


class SortItem(QTreeWidgetItem):
    """Boyut sütununu metne göre değil gerçek değere göre sıralar."""

    def __lt__(self, other):
        c = self.treeWidget().sortColumn()
        a, b = self.data(c, Qt.UserRole), other.data(c, Qt.UserRole)
        if a is not None and b is not None:
            return a < b
        return self.text(c).lower() < other.text(c).lower()


def tree(headers, stretch=0, widths=None):
    t = QTreeWidget()
    t.setHeaderLabels(headers)
    t.setAlternatingRowColors(True)
    t.setUniformRowHeights(True)
    t.setTextElideMode(Qt.ElideMiddle)
    t.header().setStretchLastSection(False)
    for i in range(len(headers)):
        t.header().setSectionResizeMode(i, QHeaderView.Stretch if i == stretch
                                        else QHeaderView.Interactive)
        if i != stretch:
            t.setColumnWidth(i, (widths or {}).get(i, 120))
    return t


def reveal(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


class Gauge(QWidget):
    """Ana sayfadaki disk göstergesi."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(250, 250)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.refresh()

    def refresh(self, junk=0):
        import shutil
        u = shutil.disk_usage(core.SYS_DRIVE)
        self.used, self.total, self.junk = u.total - u.free, u.total, min(junk, u.total)
        self.setAccessibleName(f"C sürücüsü: {fmt_size(self.used)} / {fmt_size(self.total)} dolu")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height()) - 34
        r = QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s)
        start, span = 225 * 16, -270 * 16

        def arc(color, a, b):
            p.setPen(QPen(color, 20, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(r, int(start + span * a), int(span * (b - a)))

        frac, jf = self.used / self.total, self.junk / self.total
        arc(QColor("#e3ebe7"), 0, 1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#4fd3a0"))
        g.setColorAt(1, QColor(GREEN))
        arc(g, 0, frac)
        if jf:
            arc(QColor("#f08a3c"), max(0, frac - max(jf, 0.012)), frac)
        f = QFont(self.font())

        def text(t, dy, px, color, bold=False):
            f.setPixelSize(px)
            f.setBold(bold)
            p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(r.translated(0, dy), Qt.AlignCenter, t)

        text("C sürücüsü", -44, 15, MUTED)
        text(f"%{frac * 100:.0f}", -4, 46, INK, True)
        text("dolu", 32, 15, MUTED)
        text(f"{fmt_size(self.total - self.used)} boş", s / 2 - 12, 15, INK, True)


class Page(QWidget):
    title = subtitle = ""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(28, 22, 28, 20)
        self.lay.setSpacing(12)
        if self.title:
            self.lay.addWidget(label(self.title, "h1"))
            self.lay.addWidget(label(self.subtitle, "sub", True))
        self.build()

    def build(self): ...
    def on_show(self): ...

    def row(self, *widgets):
        h = QHBoxLayout()
        h.setSpacing(8)
        for w in widgets:
            h.addStretch() if w is None else h.addWidget(w)
        self.lay.addLayout(h)

    def ask(self, title, text, yes, info=""):
        m = QMessageBox(QMessageBox.Question, title, text, parent=self)
        m.setInformativeText(info)
        y = m.addButton(yes, QMessageBox.AcceptRole)
        n = m.addButton("Vazgeç", QMessageBox.RejectRole)
        m.setDefaultButton(n)
        m.setEscapeButton(n)
        m.exec()
        return m.clickedButton() is y

    def tell(self, title, text):
        m = QMessageBox(QMessageBox.Information, title, text, parent=self)
        m.addButton("Tamam", QMessageBox.AcceptRole)
        m.exec()


class ReportDialog(QDialog):
    """Günlüğü gösterir. Kullanıcı kopyalamadan hiçbir şey bilgisayardan çıkmaz."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Hata bildir")
        self.resize(760, 520)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(label("Hata bildir", "cardTitle"))
        v.addWidget(label(
            "Düğmeye basınca aşağıdaki günlük panoya kopyalanır ve GitHub'daki hata formu açılır. "
            "Günlüğü formdaki kutuya yapıştırın. Form herkese açıktır: kullanıcı adınız gizlenir ama "
            "klasör ya da dosya adları görünebilir. İstemediğiniz satırları burada silebilirsiniz.",
            "sub", True))
        self.text = QPlainTextEdit(core.log_tail() or "Günlük boş.")
        self.text.setAccessibleName("Günlük")
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        v.addWidget(self.text, 1)
        h = QHBoxLayout()
        h.addWidget(button("Günlük klasörünü aç", lambda: reveal(str(core.log_path()))))
        h.addStretch()
        h.addWidget(button("Kapat", self.reject))
        h.addWidget(button("Kopyala ve formu aç", self.send, "primary"))
        v.addLayout(h)

    def send(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        QDesktopServices.openUrl(QUrl(ISSUE_URL))
        self.accept()


class HomePage(Page):
    def build(self):
        self.head = label("Bilgisayarınızı tarayın", "h1")
        self.sub = label("Tarama hiçbir şeyi silmez; önce ne bulunduğunu görürsünüz.", "sub", True)
        self.lay.addWidget(self.head)
        self.lay.addWidget(self.sub)
        body = QHBoxLayout()
        body.setSpacing(24)
        left = QVBoxLayout()
        self.gauge = Gauge()
        left.addWidget(self.gauge, 1)
        self.main = button("Tara", self.main_action, "hero")
        left.addWidget(self.main, 0, Qt.AlignHCenter)
        self.again = button("Yeniden tara", self.scan)
        self.again.hide()
        left.addWidget(self.again, 0, Qt.AlignHCenter)
        body.addLayout(left, 1)
        cards = QVBoxLayout()
        cards.setSpacing(14)
        self.cards = {}
        for key, ic, title, act, page in (
                ("junk", "drive", "Gereksiz dosyalar", "Ayrıntılar", 1),
                ("large", "large", "Büyük dosyalar", "İncele ve taşı", 2),
                ("dup", "dup", "Kopya dosyalar", "İncele ve sil", 3)):
            c = QFrame()
            c.setObjectName("card")
            c.setFixedWidth(280)
            v = QVBoxLayout(c)
            v.setContentsMargins(18, 14, 18, 14)
            top = QHBoxLayout()
            i = QLabel()
            i.setPixmap(icon(ic, GREEN, 24))
            top.addWidget(i)
            top.addWidget(label(title, "cardTitle"))
            top.addStretch()
            v.addLayout(top)
            val = label("–", "big")
            v.addWidget(val)
            v.addWidget(button(act, lambda n=page: self.win.go(n)))
            self.cards[key] = val
            cards.addWidget(c)
        cards.addStretch()
        body.addLayout(cards)
        self.lay.addLayout(body, 1)

    def main_action(self):
        junk = self.win.pages[1]
        if self.win.scanned and junk.selected_size():
            junk.clean()
        else:
            self.scan()

    def scan(self):
        large, dup = self.win.pages[2], self.win.pages[3]

        def work(ctx, mb):
            return (core.scan_junk(ctx), core.scan_large(ctx, None, mb),
                    core.scan_duplicates(ctx))

        def ok(res):
            self.win.scanned = True
            self.win.pages[1].load(res[0])
            large.load(res[1])
            dup.load(res[2])
        self.win.run(work, ok, large.mb.value())

    def refresh(self):
        w = self.win
        j, l, d = w.pages[1], w.pages[2], w.pages[3]
        self.gauge.refresh(j.selected_size())
        if j.cats:
            self.cards["junk"].setText(fmt_size(sum(c.size for c in j.cats)))
        if l.items is not None:
            self.cards["large"].setText(fmt_size(sum(x[1] for x in l.items)))
        if d.groups is not None:
            self.cards["dup"].setText(fmt_size(core.dup_waste(d.groups)))
        if w.scanned:
            sel = j.selected_size()
            self.head.setText(f"{fmt_size(sel)} güvenle temizlenebilir" if sel
                              else "Temizlenecek gereksiz dosya yok")
            self.sub.setText("Büyük ve kopya dosyalar otomatik silinmez; hangisinin gideceğini siz seçersiniz.")
            self.main.setText("Hemen temizle" if sel else "Yeniden tara")
            self.again.setVisible(bool(sel))


class Tile(QFrame):
    def __init__(self, cat, page):
        super().__init__()
        self.cat = cat
        self.setObjectName("tile")
        need = cat.admin and core.IS_WIN and not core.is_admin()
        usable = bool(cat.count) and not need
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 11, 14, 9)
        h.setSpacing(12)
        im = QLabel()
        im.setPixmap(icon(cat.icon, GREEN if usable else "#93a09b", 28))
        h.addWidget(im, 0, Qt.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(label(cat.title, "cardTitle"), 1)
        top.addWidget(label(fmt_size(cat.size), "pill" if usable else "small"))
        top.setSpacing(10)
        self.box = QCheckBox()
        self.box.setAccessibleName(cat.title)
        self.box.setChecked(usable and cat.default)
        self.box.toggled.connect(self.paint_state)
        self.box.toggled.connect(lambda *_: page.changed())
        top.addWidget(self.box)
        v.addLayout(top)
        v.addWidget(label("Görmek ve temizlemek için yönetici olarak başlatın" if need else cat.desc,
                          "small", True))
        if usable and cat.files:
            v.addWidget(button(f"{cat.count} dosyayı gör", lambda: page.details(cat), "linkbtn"),
                        0, Qt.AlignLeft)
        v.addStretch()
        h.addLayout(v, 1)
        self.setProperty("usable", "true" if usable else "false")
        self.setEnabled(usable)
        self.paint_state()

    def paint_state(self, *_):
        self.setProperty("on", "true" if self.box.isChecked() else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.box.toggle()


class JunkPage(Page):
    title = "C sürücüsü temizliği"
    subtitle = ("Yalnızca bilinen önbellek ve geçici klasörlere bakar. Bu dosyalar kalıcı silinir; "
                "silmeden önce her kutunun içindekileri görebilirsiniz.")

    def build(self):
        self.cats, self.tiles = [], []
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lay.addWidget(self.area, 1)
        self.sum = label("Henüz taranmadı", "sub")
        self.go_btn = button("Seçilenleri temizle", self.clean, "primary")
        self.go_btn.setEnabled(False)
        self.row(self.sum, None, button("Tara", self.scan), self.go_btn)

    def scan(self):
        self.win.run(core.scan_junk, self.load)

    def load(self, cats):
        self.cats, self.tiles = cats, []
        box = QWidget()
        box.setObjectName("scroll")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 10, 0)
        v.setSpacing(10)
        for head, flag in (("Güvenle silinebilir", True), ("Size bağlı", False)):
            group = [c for c in cats if c.default == flag]
            v.addWidget(label(f"{head} · {fmt_size(sum(c.size for c in group))}", "cardTitle"))
            g = QGridLayout()
            g.setSpacing(10)
            g.setColumnStretch(0, 1)
            g.setColumnStretch(1, 1)
            for i, c in enumerate(sorted(group, key=lambda c: -c.size)):
                t = Tile(c, self)
                self.tiles.append(t)
                g.addWidget(t, i // 2, i % 2)
            v.addLayout(g)
        v.addStretch()
        self.area.setWidget(box)
        self.changed()

    def details(self, cat):
        d = QDialog(self)
        d.setWindowTitle(cat.title)
        d.resize(780, 480)
        v = QVBoxLayout(d)
        top = sorted(cat.files, key=lambda f: -f[1])[:500]
        v.addWidget(label(f"{cat.count} dosya, {fmt_size(cat.size)}"
                          + (". En büyük 500 dosya gösteriliyor" if cat.count > 500 else "")))
        t = tree(["Dosya", "Boyut"], 0, {1: 110})
        t.setRootIsDecorated(False)
        for p, s in top:
            it = QTreeWidgetItem([p, fmt_size(s)])
            it.setToolTip(0, p)
            t.addTopLevelItem(it)
        v.addWidget(t)
        v.addWidget(button("Kapat", d.accept), 0, Qt.AlignRight)
        d.exec()

    def selected(self):
        return [t.cat for t in self.tiles if t.box.isChecked()]

    def selected_size(self):
        return sum(c.size for c in self.selected())

    def changed(self):
        self.sum.setText(f"Seçilen: {fmt_size(self.selected_size())}")
        self.go_btn.setEnabled(bool(self.selected()))
        self.win.badge(1, sum(c.size for c in self.cats))
        self.win.refresh_home()

    def clean(self):
        sel = self.selected()
        info = "\n".join(f"• {c.title}: {fmt_size(c.size)}" for c in sel)
        if any(c.icon == "globe" for c in sel):
            info += "\n\nEn iyi sonuç için tarayıcıları kapatın."
        if not self.ask("Temizlik", f"{fmt_size(self.selected_size())} kalıcı olarak silinsin mi?",
                        "Temizle", info):
            return

        def ok(r):
            msg = f"{fmt_size(r['freed'])} yer açıldı ({r['removed']} dosya)."
            if r["skipped"]:
                msg += f"\n{r['skipped']} dosya kullanımda olduğu ya da izin gerektiği için atlandı."
            self.tell("Temizlik bitti", msg)
            self.scan()
        self.win.run(core.clean_junk, ok, sel)


class Combo(QComboBox):
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(MUTED), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 18, self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


def type_combo(slot):
    c = Combo()
    c.addItems(["Tüm türler", *core.FILE_TYPES, "Diğer"])
    c.setAccessibleName("Dosya türü")
    c.currentIndexChanged.connect(lambda *_: slot())
    return c


class LargePage(Page):
    title = "Büyük dosyaları taşı"
    subtitle = ("Kullanıcı klasörünüzdeki büyük dosyaları başka bir sürücüye taşır ya da siler. "
                "Kopya doğrulanmadan asıl dosya silinmez.")

    def build(self):
        self.items, self.root = None, None
        self.mb = QSpinBox()
        self.mb.setRange(10, 10000)
        self.mb.setValue(100)
        self.mb.setSuffix(" MB")
        self.mb.setButtonSymbols(QSpinBox.NoButtons)
        self.where = label("Kullanıcı klasörü", "sub")
        self.kind = type_combo(self.filter)
        self.row(label("En az"), self.mb, self.kind, button("Tara", self.scan),
                 button("Başka klasör…", self.pick), self.where, None)
        self.t = tree(["Dosya", "Konum", "Değiştirilme", "Boyut", "Not"], 1,
                      {0: 190, 2: 105, 3: 95, 4: 110})
        self.t.setTextElideMode(Qt.ElideRight)
        self.t.setRootIsDecorated(False)
        self.t.setSortingEnabled(True)
        self.t.sortByColumn(3, Qt.DescendingOrder)
        self.t.itemChanged.connect(lambda *_: self.changed())
        self.t.itemDoubleClicked.connect(lambda i, _: reveal(i.toolTip(0)))
        self.lay.addWidget(self.t, 1)
        self.sum = label("Çift tıklama dosyanın klasörünü açar", "sub")
        self.del_btn = button("Çöpe at", self.trash)
        self.mv_btn = button("Seçilenleri taşı…", self.move, "primary")
        self.del_btn.setEnabled(False)
        self.mv_btn.setEnabled(False)
        self.row(self.sum, None, self.del_btn, self.mv_btn)

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Taranacak klasör")
        if d:
            self.root = os.path.normpath(d)
            self.where.setText(self.root)
            self.scan()

    def scan(self):
        self.win.run(core.scan_large, self.load, self.root, self.mb.value())

    def load(self, items):
        self.items = items
        self.t.blockSignals(True)
        self.t.setSortingEnabled(False)
        self.t.clear()
        for path, size, m in items:
            own = core.owned_by_program(path)
            it = SortItem([os.path.basename(path), core.short_path(os.path.dirname(path)),
                           time.strftime("%d.%m.%Y", time.localtime(m)), fmt_size(size),
                           "Programa ait" if own else ""])
            if own:
                it.setForeground(4, QColor(ORANGE))
                it.setToolTip(4, "Tek başına taşınır ya da silinirse program bozulabilir")
            it.setData(2, Qt.UserRole, m)
            it.setData(3, Qt.UserRole, size)
            it.setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter)
            it.setToolTip(0, path)
            it.setToolTip(1, path)
            it.setCheckState(0, Qt.Unchecked)
            self.t.addTopLevelItem(it)
        self.t.setSortingEnabled(True)
        self.t.blockSignals(False)
        self.win.badge(2, sum(x[1] for x in items))
        self.filter()
        self.win.refresh_home()

    def filter(self):
        """Gizlenen satırın işareti kalkar: görünmeyen dosya işleme girmesin."""
        k = self.kind.currentText() if self.kind.currentIndex() else None
        self.t.blockSignals(True)
        for i in range(self.t.topLevelItemCount()):
            it = self.t.topLevelItem(i)
            hide = bool(k) and core.file_type(it.toolTip(0)) != k
            it.setHidden(hide)
            if hide:
                it.setCheckState(0, Qt.Unchecked)
        self.t.blockSignals(False)
        self.changed()

    def selected(self):
        its = [self.t.topLevelItem(i) for i in range(self.t.topLevelItemCount())]
        return [(i.toolTip(0), i.data(3, Qt.UserRole)) for i in its if i.checkState(0) == Qt.Checked]

    def changed(self):
        s = self.selected()
        self.sum.setText(f"{len(s)} dosya seçili: {fmt_size(sum(x[1] for x in s))}" if s
                         else f"{len(self.items or [])} dosya bulundu. Çift tıklama klasörünü açar")
        self.del_btn.setEnabled(bool(s))
        self.mv_btn.setEnabled(bool(s))

    def owned_note(self, paths):
        n = sum(core.owned_by_program(p) for p in paths)
        return (f"\n\nDikkat: {n} dosya bir programa ait görünüyor. Program bozulabilir; "
                "gereksizse programı ya da eklentiyi kaldırmak daha güvenlidir." if n else "")

    def move(self):
        paths = [p for p, _ in self.selected()]
        d = QFileDialog.getExistingDirectory(self, "Dosyaların taşınacağı klasör")
        if not d:
            return
        d = os.path.normpath(d)
        same = [p for p in paths if os.path.splitdrive(p)[0].lower() == os.path.splitdrive(d)[0].lower()]
        if core.IS_WIN and same:
            self.tell("Aynı sürücü", "Yer açmak için başka bir sürücüde klasör seçin.")
            return
        if not self.ask("Taşıma", f"{len(paths)} dosya şuraya taşınsın mı?\n{d}", "Taşı",
                        "Bu dosyaları kullanan programlar (oyun, sanal makine vb.) yeni yeri "
                        "kendiliğinden bulamaz." + self.owned_note(paths)):
            return
        self.win.run(core.move_files, lambda r: self.after(r, "taşındı"), paths, d)

    def trash(self):
        paths = [p for p, _ in self.selected()]
        if self.ask("Çöpe at", f"{len(paths)} dosya Geri Dönüşüm Kutusu'na gönderilsin mi?", "Çöpe at",
                    self.owned_note(paths).strip()):
            self.win.run(core.trash_files, lambda r: self.after(r, "çöpe atıldı"), paths)

    def after(self, r, verb):
        msg = f"{len(r['ok'])} dosya {verb}."
        if r["failed"]:
            msg += f"\n{len(r['failed'])} dosyaya dokunulamadı (kullanımda, izin yok ya da kutuya sığmıyor)."
        self.tell("Bitti", msg)
        gone = {x[0] if isinstance(x, tuple) else x for x in r["ok"]}
        self.load([x for x in self.items if x[0] not in gone])


class DupPage(Page):
    title = "Kopya dosyalar"
    subtitle = ("Adına değil içeriğine bakar; program klasörlerini (AppData, .vscode vb.) taramaz. Silinenler Geri Dönüşüm Kutusu'na gider "
                "ve her gruptan en az bir dosya her zaman kalır.")

    def build(self):
        self.groups, self.root = None, None
        self.where = label("Kullanıcı klasörü, 1 MB ve üzeri", "sub")
        self.kind = type_combo(self.filter)
        self.row(self.kind, button("Tara", self.scan), button("Başka klasör…", self.pick),
                 self.where, None)
        self.t = tree(["Dosya", "Değiştirilme", "Boyut"], 0, {1: 120, 2: 110})
        self.t.itemChanged.connect(lambda *_: self.changed())
        self.t.itemDoubleClicked.connect(lambda i, _: i.parent() and reveal(i.toolTip(0)))
        self.lay.addWidget(self.t, 1)
        self.sum = label("Henüz taranmadı", "sub")
        self.auto = button("En eskisi kalsın, diğerlerini seç", lambda: self.pick_copies(True))
        self.none = button("Seçimi kaldır", lambda: self.pick_copies(False))
        self.go_btn = button("Seçilenleri çöpe at", self.trash, "primary")
        for b in (self.auto, self.none, self.go_btn):
            b.setEnabled(False)
        self.row(self.sum, None, self.none, self.auto, self.go_btn)

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Taranacak klasör")
        if d:
            self.root = os.path.normpath(d)
            self.where.setText(self.root)
            self.scan()

    def scan(self):
        self.win.run(core.scan_duplicates, self.load, self.root)

    def load(self, groups):
        self.groups = groups
        self.t.blockSignals(True)
        self.t.clear()
        for n, g in enumerate(groups):
            top = QTreeWidgetItem([f"{os.path.basename(g['files'][0][0])}  ({len(g['files'])} aynı dosya)",
                                   "", fmt_size(g["size"])])
            top.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            self.t.addTopLevelItem(top)
            for path, m in g["files"]:
                it = QTreeWidgetItem(top, [path, time.strftime("%d.%m.%Y", time.localtime(m / 1e9)), ""])
                it.setToolTip(0, path)
                it.setCheckState(0, Qt.Unchecked)
            top.setExpanded(n < 100)
        self.t.blockSignals(False)
        self.win.badge(3, core.dup_waste(groups))
        self.filter()
        self.win.refresh_home()

    def filter(self):
        k = self.kind.currentText() if self.kind.currentIndex() else None
        self.t.blockSignals(True)
        for top in self.tops():
            hide = bool(k) and core.file_type(top.child(0).toolTip(0)) != k
            top.setHidden(hide)
            for i in range(top.childCount() if hide else 0):
                top.child(i).setCheckState(0, Qt.Unchecked)
        self.t.blockSignals(False)
        self.changed()

    def tops(self):
        return [self.t.topLevelItem(i) for i in range(self.t.topLevelItemCount())]

    def pick_copies(self, on):
        self.t.blockSignals(True)
        for top in self.tops():
            for i in range(top.childCount()):
                top.child(i).setCheckState(0, Qt.Checked if on and i and not top.isHidden() else Qt.Unchecked)
        self.t.blockSignals(False)
        self.changed()

    def changed(self):
        self.sel, size, self.full = set(), 0, 0
        for top, g in zip(self.tops(), self.groups or []):
            ch = [top.child(i).toolTip(0) for i in range(top.childCount())
                  if top.child(i).checkState(0) == Qt.Checked]
            self.sel.update(ch)
            size += len(ch) * g["size"]
            self.full += len(ch) == len(g["files"])
        if self.full:
            self.sum.setText(f"{self.full} grupta tüm dosyalar seçili; en az birini bırakın")
        elif self.sel:
            self.sum.setText(f"{len(self.sel)} dosya seçili: {fmt_size(size)}")
        else:
            self.sum.setText(f"{len(self.groups or [])} grup, {fmt_size(core.dup_waste(self.groups or []))} fazlalık")
        self.go_btn.setEnabled(bool(self.sel) and not self.full)
        self.auto.setEnabled(bool(self.groups))
        self.none.setEnabled(bool(self.sel))

    def trash(self):
        if not self.ask("Kopyaları sil", f"{len(self.sel)} kopya Geri Dönüşüm Kutusu'na gönderilsin mi?",
                        "Çöpe at", "Yer, kutuyu boşalttığınızda açılır."):
            return

        def ok(r):
            msg = f"{len(r['ok'])} dosya Geri Dönüşüm Kutusu'na gönderildi."
            if r["failed"]:
                msg += f"\n{len(r['failed'])} dosya atlandı (değişmiş, kullanımda ya da kutuya sığmıyor)."
            self.tell("Bitti", msg)
            gone = set(r["ok"])
            left = [{"size": g["size"], "files": [f for f in g["files"] if f[0] not in gone]}
                    for g in self.groups]
            self.load([g for g in left if len(g["files"]) > 1])
        self.win.run(core.trash_duplicates, ok, self.groups, set(self.sel))


class RelocatePage(Page):
    title = "Dizin taşıma"
    subtitle = ("Klasörü başka bir diske taşır, eski yerine bağlantı bırakır. Programlar "
                "klasörü eski yolundan kullanmaya devam eder. İstediğinizde geri alabilirsiniz.")

    def build(self):
        self.lay.addWidget(label("Kullanıcı klasörünüzdeki klasörler (50 MB üzeri)", "cardTitle"))
        self.t = tree(["Klasör", "Boyut"], 0, {1: 120})
        self.t.setRootIsDecorated(False)
        self.t.itemSelectionChanged.connect(self.sync)
        self.lay.addWidget(self.t, 3)
        self.mv = button("Seçileni taşı…", self.move_sel, "primary")
        self.row(button("Boyutları hesapla", self.scan), None,
                 button("Başka klasör taşı…", self.pick), self.mv)
        self.lay.addWidget(label("Taşınanlar", "cardTitle"))
        self.h = tree(["Eski yer", "Şimdiki yer", "Boyut"], 0, {1: 340, 2: 105})
        self.h.setRootIsDecorated(False)
        self.h.itemSelectionChanged.connect(self.sync)
        self.lay.addWidget(self.h, 2)
        self.undo_btn = button("Geri al", self.undo)
        self.row(None, self.undo_btn)
        self.on_show()

    def sync(self):
        self.mv.setEnabled(bool(self.t.selectedItems()))
        self.undo_btn.setEnabled(bool(self.h.selectedItems()))

    def on_show(self):
        self.hist = core.load_history()
        self.h.clear()
        for x in self.hist:
            it = QTreeWidgetItem([x["src"], x["dst"], fmt_size(x["size"])])
            it.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            self.h.addTopLevelItem(it)
        self.sync()

    def scan(self):
        self.win.run(core.folder_sizes, self.load)

    def load(self, items):
        self.t.clear()
        for p, s in items:
            it = QTreeWidgetItem([p, fmt_size(s)])
            it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            self.t.addTopLevelItem(it)
        self.sync()

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Taşınacak klasör")
        if d:
            self.start(os.path.normpath(d))

    def move_sel(self):
        self.start(self.t.selectedItems()[0].text(0))

    def start(self, src):
        try:
            core.check_relocatable(src)
        except core.UserError as e:
            self.tell("Taşınamaz", str(e))
            return
        d = QFileDialog.getExistingDirectory(self, "Hedef konum (başka bir sürücüde)")
        if not d:
            return
        d = os.path.normpath(d)
        if not self.ask("Dizin taşıma", f"{src}\n→ {os.path.join(d, os.path.basename(src))}", "Taşı",
                        "Klasörü kullanan programları kapatın. Hedef disk çıkarılırsa klasöre "
                        "erişemezsiniz."):
            return
        self.win.run(core.relocate, lambda r: self.after(r, "Klasör taşındı."), src, d)

    def undo(self):
        item = self.hist[self.h.indexOfTopLevelItem(self.h.selectedItems()[0])]
        if self.ask("Geri al", f"Klasör eski yerine dönsün mü?\n{item['src']}", "Geri al",
                    f"C sürücüsünde {fmt_size(item['size'])} yer gerekir."):
            self.win.run(core.undo_relocate, lambda r: self.after(r, "Klasör eski yerine döndü."), item)

    def after(self, r, msg):
        if r["leftover"]:
            msg += f"\nEski kopyanın bir kısmı silinemedi; elle silebilirsiniz:\n{r['leftover']}"
        self.tell("Bitti", msg)
        for i in reversed(range(self.t.topLevelItemCount())):
            if self.t.topLevelItem(i).text(0) == r["src"]:
                self.t.takeTopLevelItem(i)
        self.on_show()
        self.win.refresh_home()


class StartupPage(Page):
    title = "Bilgisayarı hızlandır"
    subtitle = ("Windows açılırken başlayan programlar. İşareti kaldırınca açılışta başlamaz; "
                "program silinmez ve istediğinizde geri açabilirsiniz.")

    def build(self):
        self.items = []
        self.t = tree(["Program", "Kapsam", "Komut"], 2, {0: 250, 1: 130})
        self.t.setRootIsDecorated(False)
        self.t.itemChanged.connect(self.toggle)
        self.lay.addWidget(self.t, 1)
        self.sum = label("", "sub")
        self.row(self.sum, None, button("Yenile", self.on_show))

    def on_show(self):
        self.items = core.startup_items()
        self.t.blockSignals(True)
        self.t.clear()
        for x in self.items:
            it = QTreeWidgetItem([x["name"], "Tüm kullanıcılar" if x["admin"] else "Bu kullanıcı", x["cmd"]])
            it.setToolTip(2, x["cmd"])
            it.setCheckState(0, Qt.Checked if x["enabled"] else Qt.Unchecked)
            self.t.addTopLevelItem(it)
        self.t.blockSignals(False)
        self.sum.setText(f"{sum(x['enabled'] for x in self.items)} program açılışta başlıyor")

    def toggle(self, it, _):
        try:
            core.set_startup(self.items[self.t.indexOfTopLevelItem(it)], it.checkState(0) == Qt.Checked)
        except (core.UserError, OSError) as e:
            self.tell("Değiştirilemedi", str(e))
        self.on_show()


class ShortcutPage(Page):
    title = "Bozuk kısayolları temizle"
    subtitle = ("Masaüstü ve Başlat menüsünde, hedefi artık olmayan kısayollar. Hedefi geri "
                "getirecekseniz (ör. yeniden kuracağınız program) kısayolu silmeyin.")

    def build(self):
        self.items = []
        self.t = tree(["Kısayol", "Bulunamayan hedef"], 1, {0: 300})
        self.t.setRootIsDecorated(False)
        self.lay.addWidget(self.t, 1)
        self.sum = label("Henüz taranmadı", "sub")
        self.go_btn = button("Seçilenleri çöpe at", self.trash, "primary")
        self.go_btn.setEnabled(False)
        self.row(self.sum, None, button("Tara", self.scan), self.go_btn)

    def scan(self):
        self.win.run(core.scan_shortcuts, self.load)

    def load(self, items):
        self.t.clear()
        for path, target in items:
            it = QTreeWidgetItem([os.path.basename(path)[:-4], target])
            it.setToolTip(0, path)
            it.setCheckState(0, Qt.Unchecked)
            self.t.addTopLevelItem(it)
        self.sum.setText(f"{len(items)} bozuk kısayol" if items else "Bozuk kısayol yok")
        self.go_btn.setEnabled(bool(items))

    def trash(self):
        its = [self.t.topLevelItem(i) for i in range(self.t.topLevelItemCount())]
        paths = [i.toolTip(0) for i in its if i.checkState(0) == Qt.Checked]
        if not paths or not self.ask("Kısayollar", f"{len(paths)} kısayol çöpe atılsın mı?", "Çöpe at"):
            return

        def ok(r):
            msg = f"{len(r['ok'])} kısayol kaldırıldı."
            if r["failed"]:
                msg += f"\n{len(r['failed'])} kısayol için yönetici izni gerekiyor."
            self.tell("Bitti", msg)
            self.scan()
        self.win.run(core.trash_files, ok, paths)


class ToolsPage(Page):
    title = "Bilgisayar optimizasyonu"
    subtitle = "Windows'un kendi bakım araçlarına kısa yol. Ayarlarınız habersiz değiştirilmez."

    def build(self):
        g = QGridLayout()
        g.setSpacing(14)
        hib = core.hibernate_size()
        tools = [
            ("Depolama Algılayıcısı", "Windows'un otomatik temizliğini açın ya da ayarlayın.",
             "Aç", lambda: core.shell_run("ms-settings:storagepolicies")),
            ("Disk Temizleme", "Eski Windows kurulumu ve güncelleme artıkları için.",
             "Aç", lambda: core.shell_run("cleanmgr.exe", "/d C:")),
            ("Sürücüleri iyileştir", "SSD için TRIM, HDD için birleştirme.",
             "Aç", lambda: core.shell_run("dfrgui.exe")),
            ("Güç planı", "Performans ve pil tercihini değiştirin.",
             "Aç", lambda: core.shell_run("ms-settings:powersleep")),
            ("DNS önbelleği", "Bazı siteler açılmıyorsa işe yarayabilir.",
             "Temizle", lambda: self.win.run(core.flush_dns, lambda m: self.tell("Bitti", m))),
            ("Hazırda bekletme" + (f" · {fmt_size(hib)}" if hib else ""),
             "Kapatırsanız dosyası silinir; hazırda bekletme ve hızlı başlatma çalışmaz."
             if hib else "Kapalı. Açarsanız C sürücüsünde yer kaplar.",
             "Kapat" if hib else "Aç", lambda: self.hibernate(not hib)),
            ("Görev Yöneticisi", "Belleği ve işlemciyi neyin kullandığını görün.",
             "Aç", lambda: core.shell_run("taskmgr.exe")),
        ]
        for i, (t, d, b, fn) in enumerate(tools):
            c = QFrame()
            c.setObjectName("card")
            v = QVBoxLayout(c)
            v.setContentsMargins(18, 16, 18, 16)
            v.addWidget(label(t, "cardTitle"))
            v.addWidget(label(d, "sub", True))
            v.addStretch()
            v.addWidget(button(b, lambda f=fn: self.safe(f)), 0, Qt.AlignLeft)
            g.addWidget(c, i // 2, i % 2)
        self.lay.addLayout(g)
        self.lay.addStretch()

    def hibernate(self, on):
        if self.ask("Hazırda bekletme", f"Hazırda bekletme {'açılsın' if on else 'kapatılsın'} mı?",
                    "Aç" if on else "Kapat", "Windows yönetici izni isteyecek. Ayarı buradan geri "
                    "çevirebilirsiniz; durum, uygulama yeniden açılınca güncellenir."):
            core.set_hibernate(on)

    def safe(self, fn):
        try:
            fn()
        except (core.UserError, OSError, AttributeError) as e:
            self.tell("Açılamadı", str(e))


class AppsPage(Page):
    title = "Uygulama kaldır"
    subtitle = "Programın kendi kaldırma aracını başlatır. Boyutları programlar bildirir, her zaman tam değildir."

    def build(self):
        self.apps = []
        self.q = QLineEdit()
        self.q.setPlaceholderText("Program ara")
        self.q.textChanged.connect(self.filter)
        self.hide_sys = QCheckBox("Windows gereksinimlerini gizle")
        self.hide_sys.setToolTip("Visual C++, .NET, WebView2 ve sürücüler gibi, başka programların "
                                 "ya da donanımın ihtiyaç duyduğu bileşenler")
        self.hide_sys.setChecked(True)
        self.hide_sys.toggled.connect(lambda *_: self.filter())
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(self.q, 1)
        top.addWidget(self.hide_sys)
        self.lay.addLayout(top)
        self.t = tree(["Program", "Yayımcı", "Sürüm", "Boyut"], 0, {1: 200, 2: 130, 3: 105})
        self.t.setRootIsDecorated(False)
        self.t.setSortingEnabled(True)
        self.t.sortByColumn(0, Qt.AscendingOrder)
        self.t.itemSelectionChanged.connect(lambda: self.rm.setEnabled(bool(self.t.selectedItems())))
        self.lay.addWidget(self.t, 1)
        self.sum = label("", "sub")
        self.rm = button("Kaldır…", self.remove, "primary")
        self.rm.setEnabled(False)
        self.row(self.sum, None, button("Yenile", self.on_show), self.rm)

    def on_show(self):
        self.apps = core.installed_apps()
        self.t.setSortingEnabled(False)
        self.t.clear()
        for i, a in enumerate(self.apps):
            it = SortItem([a["name"], a["publisher"], a["version"], fmt_size(a["size"]) if a["size"] else ""])
            it.setData(3, Qt.UserRole, a["size"])
            it.setData(0, Qt.UserRole + 1, i)
            it.setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter)
            self.t.addTopLevelItem(it)
        self.t.setSortingEnabled(True)
        self.filter()

    def filter(self):
        q, hide_sys = self.q.text().lower(), self.hide_sys.isChecked()
        shown = 0
        for i in range(self.t.topLevelItemCount()):
            it = self.t.topLevelItem(i)
            essential = self.apps[it.data(0, Qt.UserRole + 1)]["essential"]
            hide = q not in (it.text(0) + it.text(1)).lower() or (hide_sys and essential)
            it.setHidden(hide)
            if hide:
                it.setSelected(False)  # görünmeyen program kaldırılamasın
            shown += not hide
        n = sum(a["essential"] for a in self.apps)
        self.sum.setText(f"{shown} program" + (f", {n} gereksinim gizli" if hide_sys and n else ""))

    def remove(self):
        a = self.apps[self.t.selectedItems()[0].data(0, Qt.UserRole + 1)]
        warn = ("Dikkat: bu bir Windows, sürücü ya da çalışma zamanı bileşeni. Kaldırırsanız başka "
                "programlar açılmayabilir.\n\n" if a["essential"] else "")
        if self.ask("Uygulama kaldır", f"{a['name']} kaldırılsın mı?", "Kaldırmayı başlat",
                    warn + "Programın kendi kaldırma penceresi açılacak. Bitince Yenile'ye basın."):
            try:
                core.uninstall(a)
            except (core.UserError, OSError) as e:
                self.tell("Başlatılamadı", str(e))


class Main(QMainWindow):
    NAV = [("home", "Ana sayfa", HomePage), ("drive", "C temizliği", JunkPage),
           ("large", "Büyük dosyalar", LargePage), ("dup", "Kopya dosyalar", DupPage),
           ("folder", "Dizin taşıma", RelocatePage), ("rocket", "Hızlandır", StartupPage),
           ("link", "Bozuk kısayollar", ShortcutPage), ("tools", "Optimizasyon", ToolsPage),
           ("trash", "Uygulama kaldır", AppsPage)]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Süpürge")
        self.setWindowIcon(QIcon(icon("drive", GREEN, 32)))
        self.resize(1120, 720)
        self.setMinimumSize(980, 620)
        self.job, self.scanned, self.pages, self.badges = None, False, [], {}
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        outer.addLayout(body, 1)

        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(264)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 16, 12, 14)
        sv.setSpacing(4)
        sv.addWidget(label("Süpürge", "brand"))
        self.group = QButtonGroup(self)
        for i, (ic, text, _) in enumerate(self.NAV):
            b = QPushButton()
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setFixedHeight(46)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(text)
            h = QHBoxLayout(b)
            h.setContentsMargins(12, 0, 10, 0)
            h.setSpacing(11)
            im, bd = QLabel(), label("", "badge")
            im.setPixmap(icon(ic, INK, 20))
            bd.setFixedHeight(20)
            bd.hide()
            for w in (im, label(text), None, bd):
                h.addStretch() if w is None else h.addWidget(w)
            for w in b.findChildren(QLabel):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.badges[i] = bd
            self.group.addButton(b, i)
            sv.addWidget(b)
        sv.addStretch()
        sv.addWidget(button("Hata bildir", lambda: ReportDialog(self).exec()))
        sv.addWidget(label(f"Sürüm {core.VERSION}", "small"), 0, Qt.AlignHCenter)
        if core.IS_WIN and not core.is_admin():
            sv.addWidget(button("Yönetici olarak başlat", self.elevate))
        body.addWidget(side)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        for _, _, cls in self.NAV:
            p = cls(self)
            self.pages.append(p)
            self.stack.addWidget(p)
        self.group.idClicked.connect(self.go)

        self.bar = QFrame()
        self.bar.setObjectName("status")
        bh = QHBoxLayout(self.bar)
        bh.setContentsMargins(20, 10, 20, 10)
        self.msg = label()
        self.msg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.prog = QProgressBar()
        self.prog.setTextVisible(False)
        self.prog.setFixedWidth(200)
        self.stop = button("İptal", self.cancel)
        for w, s in ((self.msg, 1), (self.prog, 0), (self.stop, 0)):
            bh.addWidget(w, s)
        self.bar.hide()
        outer.addWidget(self.bar)
        self.go(0)

    def go(self, i):
        self.group.button(i).setChecked(True)
        self.stack.setCurrentIndex(i)
        if not self.job:
            self.pages[i].on_show()

    def badge(self, i, size):
        self.badges[i].setText(fmt_size(size))
        self.badges[i].setVisible(size > 0)

    def refresh_home(self):
        self.pages[0].refresh()

    def elevate(self):
        try:
            core.restart_as_admin()
            self.close()
        except core.UserError:
            pass  # kullanıcı izin penceresini kapattı

    def run(self, fn, ok, *args):
        """Tek seferde tek iş: sayfalar iş sürerken kilitlenir."""
        if self.job:
            return
        self.job = Job(fn, args, self)
        self.result = None
        self.job.progress.connect(self.on_progress)
        self.job.done.connect(lambda r: setattr(self, "result", lambda: ok(r)))
        self.job.failed.connect(lambda e: setattr(
            self, "result", lambda: self.pages[0].tell("İşlem tamamlanamadı", e)))
        self.job.finished.connect(self.finished)
        self.stack.setEnabled(False)
        self.stop.setEnabled(True)
        self.msg.setText("Başlıyor…")
        self.prog.setRange(0, 0)
        self.bar.show()
        self.job.start()

    def on_progress(self, text, pct):
        self.msg.setText(self.msg.fontMetrics().elidedText(text, Qt.ElideMiddle, self.msg.width()))
        self.prog.setRange(0, 0 if pct < 0 else 100)
        if pct >= 0:
            self.prog.setValue(pct)

    def cancel(self):
        if self.job:
            self.job.ctx.cancelled = True
            self.stop.setEnabled(False)
            self.msg.setText("Durduruluyor…")

    def finished(self):
        self.job.deleteLater()
        self.job = None
        self.stack.setEnabled(True)
        self.bar.hide()
        if self.result:
            self.result()

    def closeEvent(self, e):
        if self.job:
            self.cancel()
            self.job.wait()  # taşıma yarıda kesilmesin
        e.accept()


def make_app():
    app = QApplication(sys.argv)
    app.setStyle(Style("Fusion"))
    if hasattr(app.styleHints(), "setColorScheme"):  # Qt 6.8+
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    pal = QPalette()  # Windows koyu temadayken de okunaklı kalsın
    for role, c in ((QPalette.Window, "#ffffff"), (QPalette.Base, "#ffffff"),
                    (QPalette.Text, INK), (QPalette.WindowText, INK), (QPalette.Button, "#ffffff"),
                    (QPalette.ButtonText, INK), (QPalette.Highlight, GREEN),
                    (QPalette.AlternateBase, "#f8faf9")):
        pal.setColor(role, QColor(c))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
    return app


def on_crash(kind, value, tb):
    core.log.critical("Yakalanmamış hata", exc_info=(kind, value, tb))
    sys.__excepthook__(kind, value, tb)


if __name__ == "__main__":
    core.setup_log()
    sys.excepthook = on_crash
    app = make_app()
    w = Main()
    w.show()
    sys.exit(app.exec())
