import sys
import os
import subprocess
import json
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QComboBox, QLabel, QTextBrowser, QProgressBar, QSplitter, QListWidget,
    QFileDialog
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSettings, QProcess
from PyQt6.QtGui import QColor, QFont, QKeySequence, QShortcut

class BlackArchLoader(QThread):
    tools_loaded = pyqtSignal(list, set)

    def run(self):
        tools_dict = {}
        installed = set()
        
        # 1. Sistemde kurulu paketleri al
        try:
            res_inst = subprocess.run(["pacman", "-Qq"], capture_output=True, text=True)
            if res_inst.returncode == 0:
                installed = set(res_inst.stdout.splitlines())
        except Exception:
            pass

        # 2. pacman -Sgg ile HER BİR paket ve ait olduğu grubu (kategoriyi) net olarak çek
        # -Sgg çıktısı: "blackarch-scanner nmap" şeklindedir.
        try:
            res_sgg = subprocess.run(["pacman", "-Sgg"], capture_output=True, text=True)
            if res_sgg.returncode == 0 and res_sgg.stdout.strip():
                for line in res_sgg.stdout.splitlines():
                    parts = line.strip().split()
                    if len(parts) == 2 and parts[0].startswith("blackarch-"):
                        group_name = parts[0]
                        pkg_name = parts[1]
                        
                        # "blackarch-" kısmını atıp saf kategori adını alıyoruz (ör: scanner, webapp, wireless)
                        category = group_name.replace("blackarch-", "")
                        
                        # Bir araç birden fazla grupta olabilir, ilk ve en anlamlı kategorisini yazalım
                        if pkg_name not in tools_dict:
                            tools_dict[pkg_name] = {
                                "name": pkg_name,
                                "category": category,
                                "desc": f"BlackArch {category} kategorisine ait güvenlik aracı."
                            }
        except Exception as e:
            print("pacman -Sgg hatası:", e)

        # 3. Eğer -Sgg ile alınamadıysa pacman -Sg | grep blackarch mantığını uygula
        if not tools_dict:
            try:
                res_sg = subprocess.run("pacman -Sg | grep blackarch", shell=True, capture_output=True, text=True)
                if res_sg.returncode == 0 and res_sg.stdout.strip():
                    for line in res_sg.stdout.splitlines():
                        parts = line.strip().split()
                        if len(parts) >= 2:
                            group_name = parts[0]
                            category = group_name.replace("blackarch-", "")
                            for pkg_name in parts[1:]:
                                if pkg_name and pkg_name not in tools_dict:
                                    tools_dict[pkg_name] = {
                                        "name": pkg_name,
                                        "category": category,
                                        "desc": f"BlackArch {category} kategorisine ait güvenlik aracı."
                                    }
            except Exception as e:
                print("pacman -Sg hatası:", e)

        # 4. Son çare olarak depodaki araçları çek ama kategori olarak "diğer" yaz
        if not tools_dict:
            try:
                res_sl = subprocess.run(["pacman", "-Sl", "blackarch"], capture_output=True, text=True)
                if res_sl.returncode == 0 and res_sl.stdout.strip():
                    for line in res_sl.stdout.splitlines():
                        parts = line.split()
                        if len(parts) >= 2:
                            pkg_name = parts[1]
                            tools_dict[pkg_name] = {
                                "name": pkg_name,
                                "category": "blackarch-araçları",
                                "desc": "BlackArch deposu aracı."
                            }
            except Exception:
                pass

        tools = list(tools_dict.values())
        self.tools_loaded.emit(tools, installed)


class BlackArchManager(QMainWindow):
    def __init__(self):
        super().__init__()
        
        self.setWindowTitle("BlackArch Manager Pro - Ultimate Edition")
        self.resize(1200, 750)

        # --- 5. MADDE: PENCERE HAFIZASINI YÜKLE ---
        self.settings = QSettings("BlackArchPro", "WindowManager")
        if self.settings.value("geometry"):
            self.restoreGeometry(self.settings.value("geometry"))
        if self.settings.value("windowState"):
            self.restoreState(self.settings.value("windowState"))
        # ------------------------------------------
        self.tool_database = []
        self.installed_tools = set()
        # --- 13. ve 14. MADDE HAFIZALARI ---
        # QSettings None döndürse bile boş liste kullanmasını garantiye alıyoruz:
        fav_val = self.settings.value("favorites", [])
        self.favorite_tools = set(fav_val if fav_val is not None else [])
        self.recent_tools = []

        self.init_ui()
        self.apply_initial_theme()
        self.is_dark_theme = True
        
        self.start_loading_tools()

    def init_ui(self):
        self.setWindowTitle("BlackArch Manager Pro - Ultimate Edition")
        self.resize(1300, 820)  # Pencereyi daha rahat ve ferah bir varsayılan boyuta aldık
        
        # --- GENEL YAZI FONTLARINI BÜYÜTÜYORUZ ---
        font_main = self.font()
        font_main.setPointSize(11)  # Varsayılan 9-10pt yerine 11pt
        self.setFont(font_main)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(12, 12, 12, 12)  # Kenar boşluklarını ferahlattık
        main_layout.setSpacing(10)

        # ÜST PANEL: Arama, Filtreler, Sistem Güncelle, Yedekleme ve Tema Butonları
        top_layout = QHBoxLayout()
        
        self.search_scope = QComboBox()
        self.search_scope.addItems(["Her Yerde Ara", "Sadece Araç Adında Ara"])
        self.search_scope.setMinimumHeight(36)
        self.search_scope.setStyleSheet("font-size: 13px; font-weight: bold; padding: 4px 8px;")
        self.search_scope.currentIndexChanged.connect(lambda: self.filter_tools())
        top_layout.addWidget(self.search_scope)
        
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Araç adı veya açıklamada arayın (Ctrl+F)...")
        self.search_box.setMinimumHeight(36)
        self.search_box.setStyleSheet("font-size: 13px; padding: 6px 10px;")
        self.search_box.textChanged.connect(lambda: self.filter_tools())
        top_layout.addWidget(self.search_box)
        
        self.clear_btn = QPushButton("X")
        self.clear_btn.setFixedSize(36, 36)
        self.clear_btn.setStyleSheet("background-color: #30363d; color: white; font-weight: bold; font-size: 14px;")
        self.clear_btn.clicked.connect(self.clear_search_filters)
        top_layout.addWidget(self.clear_btn)
        
        self.status_filter = QComboBox()
        self.status_filter.addItems(["Tüm Durumlar", "Sadece Kurulu Olanlar", "Kurulu Olmayanlar"])
        self.status_filter.setMinimumHeight(36)
        self.status_filter.setStyleSheet("font-size: 13px; font-weight: bold; padding: 4px 8px;")
        self.status_filter.currentIndexChanged.connect(lambda: self.filter_tools())
        top_layout.addWidget(self.status_filter)

        # 16. MADDE: Sistemi Güncelle Butonu
        self.sys_up_btn = QPushButton("🚀 Sistemi Güncelle")
        self.sys_up_btn.setToolTip("pacman -Syu ile tüm sistemi ve depoları günceller")
        self.sys_up_btn.setMinimumHeight(36)
        self.sys_up_btn.setStyleSheet("background-color: #238636; color: white; font-weight: bold; font-size: 12px; border-radius: 4px; padding: 4px 12px;")
        self.sys_up_btn.clicked.connect(self.system_upgrade)
        top_layout.addWidget(self.sys_up_btn)

        # 18. MADDE: Profil Yedekle / Yükle Butonları
        self.export_btn = QPushButton("💾 Dışa Aktar")
        self.export_btn.setMinimumHeight(36)
        self.export_btn.setStyleSheet("font-size: 12px; font-weight: bold; padding: 4px 10px;")
        self.export_btn.clicked.connect(self.export_installed_profile)
        top_layout.addWidget(self.export_btn)

        self.import_btn = QPushButton("📂 İçe Aktar")
        self.import_btn.setMinimumHeight(36)
        self.import_btn.setStyleSheet("font-size: 12px; font-weight: bold; padding: 4px 10px;")
        self.import_btn.clicked.connect(self.import_installed_profile)
        top_layout.addWidget(self.import_btn)

        self.theme_btn = QPushButton("🌙/☀️")
        self.theme_btn.setToolTip("Aydınlık / Karanlık Tema (Ctrl+T)")
        self.theme_btn.setFixedSize(45, 36)
        self.theme_btn.setStyleSheet("background-color: #21262d; color: #58a6ff; font-weight: bold; font-size: 14px; border-radius: 4px;")
        self.theme_btn.clicked.connect(self.toggle_theme)
        top_layout.addWidget(self.theme_btn)
        
        main_layout.addLayout(top_layout)

        # ORTA BÖLÜM: Üçlü Splitter (Alanları Genişlettik)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)

        self.category_list = QListWidget()
        self.category_list.setMinimumWidth(230)
        self.category_list.setStyleSheet("font-size: 13px; padding: 6px;")
        self.category_list.itemClicked.connect(lambda item: self.filter_tools())
        main_splitter.addWidget(self.category_list)

        # --- ARAÇ TABLOSUNU VE FONTLARINI FERAH HALE GETİRİYORUZ ---
        self.tool_table = QTableWidget()
        self.tool_table.setColumnCount(3)
        self.tool_table.setHorizontalHeaderLabels(["Araç Adı", "Kategori", "Durum"])
        self.tool_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tool_table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.tool_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tool_table.verticalHeader().setVisible(False)
        
        # Tablodaki yazı boyutlarını ve satır yüksekliklerini büyüttük
        self.tool_table.setStyleSheet("QTableWidget { font-size: 13px; } QHeaderView::section { font-size: 13px; font-weight: bold; padding: 8px; }")
        self.tool_table.verticalHeader().setDefaultSectionSize(32) # Satır yüksekliği arttı (sıkışıklık bitti)
        
        self.tool_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tool_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tool_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tool_table.currentCellChanged.connect(self.display_tool_details)
        main_splitter.addWidget(self.tool_table)

        # SAĞ PANEL: Detay Kutusu ve Butonlar
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        
        self.desc_browser = QTextBrowser()
        self.desc_browser.setStyleSheet("border: 1px solid #30363d; border-radius: 4px; font-size: 13px;")
        right_layout.addWidget(self.desc_browser)

        # 1. Satır Butonlar: Kur/Kaldır ve Aracı Başlat yan yana
        row1_layout = QHBoxLayout()
        self.install_btn = QPushButton("Tek Tıkla Kur (Pacman)")
        self.install_btn.setMinimumHeight(38)
        self.install_btn.setStyleSheet("font-size: 13px; font-weight: bold;")
        self.install_btn.clicked.connect(self.run_pacman_action)
        self.install_btn.hide()
        row1_layout.addWidget(self.install_btn)

        self.launch_btn = QPushButton("Aracı Başlat")
        self.launch_btn.setMinimumHeight(38)
        self.launch_btn.setStyleSheet("font-size: 13px; font-weight: bold;")
        self.launch_btn.clicked.connect(self.run_tool_process)
        self.launch_btn.hide()
        row1_layout.addWidget(self.launch_btn)
        right_layout.addLayout(row1_layout)

        # 2. Satır Butonlar: Favoriye Ekle ve Masaüstü Kısayolu Ekle
        row2_layout = QHBoxLayout()
        self.fav_btn = QPushButton("☆ Favorilere Ekle")
        self.fav_btn.setMinimumHeight(36)
        self.fav_btn.setStyleSheet("font-size: 12px; font-weight: bold;")
        self.fav_btn.clicked.connect(self.toggle_favorite)
        self.fav_btn.hide()
        row2_layout.addWidget(self.fav_btn)

        self.shortcut_btn = QPushButton("🔗 Masaüstüne Ekle")
        self.shortcut_btn.setMinimumHeight(36)
        self.shortcut_btn.setStyleSheet("font-size: 12px; font-weight: bold;")
        self.shortcut_btn.clicked.connect(self.create_desktop_shortcut)
        self.shortcut_btn.hide()
        row2_layout.addWidget(self.shortcut_btn)
        right_layout.addLayout(row2_layout)

        # 3. Satır Butonlar: Kategori Bazlı Kur Butonu
        self.install_cat_btn = QPushButton("Seçili Kategorideki Eksikleri Kur")
        self.install_cat_btn.setMinimumHeight(38)
        self.install_cat_btn.setStyleSheet("background-color: #1f6feb; color: white; padding: 8px; font-weight: bold; font-size: 13px; border-radius: 4px;")
        self.install_cat_btn.clicked.connect(self.install_category_tools)
        right_layout.addWidget(self.install_cat_btn)
        
        main_splitter.addWidget(right_widget)
        # Orta alanı (araç listesini) daha geniş tuttuk [230, 620, 450]
        main_splitter.setSizes([230, 620, 450])
        main_layout.addWidget(main_splitter, 1) # '1' parametresi dikeyde tüm boşluğu splitter'ın almasını sağlar

        # --- ALT PANEL: GEREKSİZ BOŞ ALAN KÜÇÜLTÜLDÜ (70px'e Çekildi) ---
        self.log_browser = QTextBrowser()
        self.log_browser.setStyleSheet("background-color: #010409; color: #58a6ff; font-family: 'Courier New', monospace; font-size: 12px; border: 1px solid #30363d; border-radius: 4px;")
        self.log_browser.setMaximumHeight(70) # Önceki 110-150px yerine kibar 70px
        self.log_browser.setPlaceholderText(">> Pacman log çıktıları burada görüntülenecek...")
        main_layout.addWidget(self.log_browser)

        # EN ALT: İlerleme Çubuğu ve Durum Etiketi
        bottom_layout = QHBoxLayout()
        self.status_label = QLabel("Araç veritabanı yükleniyor...")
        self.status_label.setStyleSheet("font-size: 12px; font-weight: bold;")
        bottom_layout.addWidget(self.status_label)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        bottom_layout.addWidget(self.progress_bar)
        main_layout.addLayout(bottom_layout)

        # --- 20. MADDE: Klavye Kısayollarını Başlat ---
        self.setup_shortcuts()

    def start_loading_tools(self):
        self.progress_bar.setRange(0, 0)
        self.status_label.setText("<b>BlackArch araçları yükleniyor...</b>")
        self.loader_thread = BlackArchLoader()
        self.loader_thread.tools_loaded.connect(self.on_tools_loaded)
        self.loader_thread.start()

    def on_tools_loaded(self, tools, installed):
        self.tool_database = tools
        self.installed_tools = installed
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.progress_bar.hide()  # Boşuna %100 yazıp durmasın, gizlensin!
        self.status_label.setText(f"<b>Toplam {len(tools)} araç yüklendi. ({len(installed)} kurulu)</b>")
        
        # --- 1. MADDE: KATEGORİLER VE ARAÇ SAYILARI ---
        self.category_list.clear()
        self.category_list.addItem(f"Tüm Kategoriler ({len(tools)})")
        
        # Benzersiz kategorileri buluyoruz
        categories = sorted(list(set(t["category"] for t in tools if t.get("category"))))
        
        for cat in categories:
            # O kategoride kaç araç olduğunu sayıyoruz
            count = sum(1 for t in tools if t.get("category") == cat)
            self.category_list.addItem(f"{cat} ({count})")
        # -----------------------------------------------
        
        # "Tüm Kategoriler" varsayılan olarak seçilsin
        self.category_list.setCurrentRow(0)
        self.load_all_tools()

    def run_pacman_action(self):
        # Tablodan seçilen TÜM satırlardaki araçları topla
        selected_rows = set(item.row() for item in self.tool_table.selectedItems())
        if not selected_rows:
            return

        packages_to_process = []
        is_remove = False

        for row in selected_rows:
            name_item = self.tool_table.item(row, 0)
            if name_item:
                pkg_name = name_item.text().strip()
                packages_to_process.append(pkg_name)
                if pkg_name in self.installed_tools:
                    is_remove = True

        if not packages_to_process:
            return

        # Sudo yerine pkexec kullanarak masaüstü grafik şifre penceremizi tetikliyoruz
        if is_remove:
            cmd = ["pkexec", "pacman", "-R", "--noconfirm"] + packages_to_process
            action_name = "Kaldırma"
        else:
            cmd = ["pkexec", "pacman", "-S", "--noconfirm", "--needed"] + packages_to_process
            action_name = "Kurulum"

        # Log ekranını temizle ve bilgilendir
        self.log_browser.clear()
        self.log_browser.append(f">> [BİLGİ] {action_name} Yetki İsteği Gönderildi: {' '.join(packages_to_process)}\n")

        # QProcess ile komutu başlat
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_pacman_output)
        self.process.readyReadStandardError.connect(self.read_pacman_output)
        self.process.finished.connect(lambda exit_code, status: self.on_pacman_finished(exit_code, packages_to_process, action_name))

        self.process.start(cmd[0], cmd[1:])

    def read_pacman_output(self):
        # 7. MADDE: Pacman arkada çalışırken gelen çıktıyı anlık okuyup log ekranına bas
        data = self.process.readAllStandardOutput().data().decode("utf-8", errors="replace")
        err_data = self.process.readAllStandardError().data().decode("utf-8", errors="replace")
        
        if data:
            self.log_browser.insertPlainText(data)
            self.log_browser.ensureCursorVisible()
        if err_data:
            self.log_browser.insertPlainText(err_data)
            self.log_browser.ensureCursorVisible()

    def on_pacman_finished(self, exit_code, packages, action_name):
        if exit_code == 0:
            self.log_browser.append(f"\n>> [BAŞARILI] {action_name} işlemi sorunsuz tamamlandı.")
            self.status_label.setText(f"<b>[Başarılı]: {len(packages)} araç için {action_name} tamamlandı.</b>")
            
            # --- 1. HUSUS ÇÖZÜMÜ: Kurulu paket listesini anında yenile ve tabloyu güncelle ---
            try:
                res_inst = subprocess.run(["pacman", "-Qq"], capture_output=True, text=True)
                if res_inst.returncode == 0:
                    self.installed_tools = set(res_inst.stdout.splitlines())
            except Exception:
                pass
            
            # Tabloyu yeni duruma göre tekrar çiz ve filtrele
            self.filter_tools()
            # ---------------------------------------------------------------------------------
        else:
            self.log_browser.append(f"\n>> [HATA] {action_name} işlemi başarısız oldu! (Çıkış Kodu: {exit_code})")
            self.status_label.setText(f"<font color='#da3633'><b>[Hata]: {action_name} işlemi başarısız (Kod: {exit_code})</b></font>")

    

    def filter_tools(self):
        search_text = self.search_box.text().lower().strip()
        scope_idx = self.search_scope.currentIndex()
        status_idx = self.status_filter.currentIndex()
        
        selected_category = ""
        current_cat_item = self.category_list.currentItem()
        if current_cat_item:
            selected_category = current_cat_item.text().split(" ")[0].strip()

        filtered = []
        for tool in self.tool_database:
            # 1. Kategori Filtresi
            if selected_category and not selected_category.startswith("Tüm") and tool["category"] != selected_category:
                continue
                
            # 2. Durum Filtresi
            is_installed = tool["name"] in self.installed_tools
            if status_idx == 1 and not is_installed:
                continue
            elif status_idx == 2 and is_installed:
                continue
                
            # 3. Arama Filtresi
            if search_text:
                if scope_idx == 1: # Sadece Araç Adında
                    if search_text not in tool["name"].lower():
                        continue
                else: # Her Yerde (Ad + Açıklama)
                    if search_text not in tool["name"].lower() and search_text not in tool["desc"].lower():
                        continue
                        
            filtered.append(tool)

        # --- TABLOYU FERAH VE BÜYÜK FONTLARLA DOLDURUYORUZ ---
        self.tool_table.setRowCount(0)
        self.tool_table.setRowCount(len(filtered))
        
        for row, tool in enumerate(filtered):
            name_item = QTableWidgetItem(tool["name"])
            name_item.setFont(self.font())  # Büyüttüğümüz 11pt ana fontu uygula
            
            cat_item = QTableWidgetItem(tool["category"])
            cat_item.setFont(self.font())
            
            is_installed = tool["name"] in self.installed_tools
            status_text = "● KURULU" if is_installed else "○ Kurulu Değil"
            status_item = QTableWidgetItem(status_text)
            
            if is_installed:
                status_item.setForeground(QColor("#3fb950"))  # Kuruluysa Yeşil
                bold_font = self.font()
                bold_font.setBold(True)
                status_item.setFont(bold_font)
            else:
                status_item.setForeground(QColor("#8b949e"))  # Değilse Gri
                status_item.setFont(self.font())
                
            self.tool_table.setItem(row, 0, name_item)
            self.tool_table.setItem(row, 1, cat_item)
            self.tool_table.setItem(row, 2, status_item)
            
            # SATIR YÜKSEKLİĞİNİ 32PX YAP (Yazılar artık üst üste binmez, çok ferah durur!)
            self.tool_table.setRowHeight(row, 32)
            
        self.status_label.setText(f"Toplam {len(self.tool_database)} araç yüklendi. ({len(self.installed_tools)} kurulu) - Listelenen: {len(filtered)}")


    def load_all_tools(self):
        self.filter_tools()

    def display_tool_details(self, row, col=0, old_row=0, old_col=0):
        if row < 0 or row >= self.tool_table.rowCount():
            self.install_btn.hide()
            self.launch_btn.hide()
            if hasattr(self, "fav_btn"):
                self.fav_btn.hide()
            if hasattr(self, "shortcut_btn"):
                self.shortcut_btn.hide()
            return
        
        name_item = self.tool_table.item(row, 0)
        if not name_item:
            return
            
        tool_name = name_item.text().strip()
        tool_info = next((t for t in self.tool_database if t["name"] == tool_name), None)
        
        if tool_info:
            is_inst = tool_name in self.installed_tools
            status_text = "<font color='#3fb950'><b>● SİSTEMDE KURULU</b></font>" if is_inst else "<font color='#d29922'><b>○ KURULU DEĞİL</b></font>"
            
            # --- PACMAN'DEN DETAYLI BİLGİLERİ VE RESMİ AÇIKLAMAYI ÇEK ---
            inst_ver, repo_ver, dl_size, inst_size, real_desc, url = self.get_package_details(tool_name)
            ver_color = "#3fb950" if inst_ver == repo_ver and is_inst else "#e3b341"
            
            # Eğer Pacman'den uzun açıklama geldiyse onu kullan, gelmediyse veritabanındakini kullan
            final_desc = real_desc if real_desc else tool_info.get("desc", "Açıklama bulunamadı.")
            
            # --- TEMA KONTROLÜ ---
            current_style = self.styleSheet() if self.styleSheet() else ""
            is_light = "background-color: #f6f8fa" in current_style
            
            bg_card = "#ffffff" if is_light else "#161b22"
            bg_code = "#f6f8fa" if is_light else "#0d1117"
            text_main = "#24292f" if is_light else "#c9d1d9"
            text_sub = "#57606a" if is_light else "#8b949e"
            border_col = "#d0d7de" if is_light else "#30363d"

            cat = tool_info.get("category", "").lower()
            if "scanner" in cat or "recon" in cat:
                example_cmd = f"{tool_name} -v -sS -p 1-1000 192.168.1.1"
                example_desc = "Hedef sistem üzerinde port ve servis taraması başlatmak için:"
            elif "webapp" in cat or "fuzzer" in cat:
                example_cmd = f"{tool_name} -u http://hedef-site.com/ --threads 10"
                example_desc = "Web uygulamasına yönelik temel tarama/fuzzing testi için:"
            elif "wireless" in cat:
                example_cmd = f"sudo {tool_name} -i wlan0mon --target-ap 00:11:22:33:44:55"
                example_desc = "Kablosuz ağ arayüzü üzerinde dinleme/test başlatmak için:"
            elif "cracker" in cat or "crypto" in cat:
                example_cmd = f"{tool_name} --wordlist /usr/share/wordlists/rockyou.txt hash.txt"
                example_desc = "Sözlük saldırısı (wordlist) ile kırma denemesi yapmak için:"
            else:
                example_cmd = f"{tool_name} --help"
                example_desc = "Aracın tüm parametrelerini ve temel kullanımını görmek için:"
            
            html_content = f"""
            <div style="font-family: 'Segoe UI', sans-serif; color: {text_main};">
                <h2 style="color: #1f6feb; margin-bottom: 4px; font-size: 18px;">$ {tool_info['name']}</h2>
                <p style="margin-top: 0px; color: {text_sub}; font-size: 12px;"><b>Kategori:</b> [{tool_info['category']}] &nbsp;|&nbsp; <b>Durum:</b> {status_text}</p>
                
                <div style="background-color: {bg_card}; border: 1px solid {border_col}; border-radius: 4px; padding: 8px 10px; margin-top: 8px; font-size: 11px;">
                    <table style="width: 100%; color: {text_sub};">
                        <tr>
                            <td><b>Sistemdeki Sürüm:</b> <font color='{ver_color}'>{inst_ver}</font></td>
                            <td><b>İndirme Boyutu:</b> <font color='{text_main}'>{dl_size}</font></td>
                        </tr>
                        <tr>
                            <td><b>Depodaki Son Sürüm:</b> <font color='#1f6feb'>{repo_ver}</font></td>
                            <td><b>Disk Kurulum Boyutu:</b> <font color='{text_main}'>{inst_size}</font></td>
                        </tr>
                        <tr>
                            <td colspan="2" style="padding-top: 4px;"><b>Web Sitesi / URL:</b> <font color='#58a6ff'>{url}</font></td>
                        </tr>
                    </table>
                </div>
                
                <div style="background-color: {bg_code}; border: 1px solid {border_col}; border-left: 3px solid #f8e3a1; border-radius: 6px; padding: 10px; margin-top: 10px;">
                    <p style="color: #d29922; font-size: 11px; margin: 0 0 5px 0;"><b>// DETAYLI PAKET AÇIKLAMASI (PACMAN -Si)</b></p>
                    <p style="color: {text_main}; font-size: 13px; line-height: 1.4; margin: 0;">{final_desc}</p>
                </div>

                <div style="background-color: {bg_card}; border-left: 3px solid #238636; padding: 10px; margin-top: 12px;">
                    <p style="color: #238636; font-size: 11px; margin: 0 0 4px 0;"><b>// NASIL KULLANILIR? (ÖRNEK SENARYO)</b></p>
                    <p style="color: {text_sub}; font-size: 11px; margin: 0 0 6px 0;">{example_desc}</p>
                    <code style="color: #238636; font-family: 'Courier New', monospace; font-size: 12px; background-color: {bg_code}; padding: 4px 8px; display: block; border-radius: 4px;">
                        &gt; {example_cmd}
                    </code>
                </div>

                <div style="background-color: {bg_card}; border-left: 3px solid #1f6feb; padding: 8px 10px; margin-top: 8px;">
                    <p style="color: #1f6feb; font-size: 11px; margin: 0 0 4px 0;"><b>TERMINAL YARDIM VE KILAVUZ:</b></p>
                    <code style="color: {text_main}; font-family: 'Courier New', monospace; font-size: 11px;">
                        &gt; {tool_info['name']} --help<br>
                        &gt; man {tool_info['name']}
                    </code>
                </div>
            </div>
            """
            self.desc_browser.setHtml(html_content)
            
            # Tüm Butonları Görünür Yap ve Duruma Göre Renklerini Ayarla
            self.install_btn.show()
            self.install_cat_btn.show()
            if hasattr(self, "fav_btn"):
                self.fav_btn.show()
                if tool_name in self.favorite_tools:
                    self.fav_btn.setText("★ Favorilerden Çıkar")
                    self.fav_btn.setStyleSheet("background-color: #d29922; color: white; padding: 8px; font-weight: bold; border-radius: 4px;")
                else:
                    self.fav_btn.setText("☆ Favorilere Ekle")
                    self.fav_btn.setStyleSheet("background-color: #6e7681; color: white; padding: 8px; font-weight: bold; border-radius: 4px;")
            
            if hasattr(self, "shortcut_btn"):
                self.shortcut_btn.show()

            if is_inst:
                self.install_btn.setText("Kaldır (Pacman -R)")
                self.install_btn.setStyleSheet("background-color: #da3633; color: white; padding: 8px; font-weight: bold; border-radius: 4px;")
                self.launch_btn.show()
                self.launch_btn.setStyleSheet("background-color: #238636; color: white; padding: 8px; font-weight: bold; border-radius: 4px;")
            else:
                self.install_btn.setText("Tek Tıkla Kur (Pacman)")
                self.install_btn.setStyleSheet("background-color: #238636; color: white; padding: 8px; font-weight: bold; border-radius: 4px;")
                self.launch_btn.hide()

    def handle_launch_action(self):
        current_item = self.tool_list.currentItem()
        if not current_item:
            return
        tool_name = current_item.data(Qt.ItemDataRole.UserRole)
        
        if tool_name not in self.installed_tools:
            self.statusBar().showMessage(f"Uyarı: {tool_name} sistemde kurulu değil.")
            return

        try:
            terminals = ["alacritty", "kitty", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"]
            launched = False
            for term in terminals:
                if subprocess.run(f"which {term}", shell=True, capture_output=True).returncode == 0:
                    if term == "gnome-terminal":
                        subprocess.Popen([term, "--", "bash", "-c", f"{tool_name}; exec bash"])
                    elif term in ["alacritty", "kitty"]:
                        subprocess.Popen([term, "-e", "bash", "-c", f"{tool_name}; exec bash"])
                    else:
                        subprocess.Popen([term, "-e", tool_name])
                    launched = True
                    break
            if not launched:
                subprocess.Popen(tool_name, shell=True)
            self.statusBar().showMessage(f"Terminalde başlatıldı: {tool_name}")
        except Exception as e:
            self.statusBar().showMessage(f"Başlatılamadı: {str(e)}")

    def handle_install_action(self):
        current_item = self.tool_list.currentItem()
        if not current_item:
            return
        tool_name = current_item.data(Qt.ItemDataRole.UserRole)
        
        if tool_name in self.installed_tools:
            cmd = f"pkexec pacman -R --noconfirm {tool_name}"
            action = "Kaldırma"
        else:
            cmd = f"pkexec pacman -S --needed --noconfirm {tool_name}"
            action = "Kurulum"

        try:
            subprocess.Popen(cmd, shell=True)
            self.statusBar().showMessage(f"{action} yetki penceresi açıldı: {tool_name}")
        except Exception as e:
            self.statusBar().showMessage(f"İşlem hatası: {str(e)}")

    def toggle_theme(self):
        current_style = self.styleSheet() if self.styleSheet() else ""
        
        if "background-color: #f6f8fa" in current_style: # Aydınlıksa Karanlığa geç
            dark_css = """
                QMainWindow, QWidget { background-color: #0d1117; color: #c9d1d9; }
                QTableWidget { background-color: #161b22; color: #c9d1d9; gridline-color: #30363d; border: none; }
                QHeaderView::section { background-color: #21262d; color: #8b949e; border: 1px solid #30363d; padding: 4px; font-weight: bold; }
                QListWidget { background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d; }
                QLineEdit { background-color: #010409; color: #c9d1d9; border: 1px solid #30363d; padding: 6px; border-radius: 4px; }
                QComboBox { background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d; padding: 4px; border-radius: 4px; }
                QTextBrowser { background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d; }
            """
            self.setStyleSheet(dark_css)
        else: # Karanlıksa Aydınlığa geç
            light_css = """
                QMainWindow, QWidget { background-color: #f6f8fa; color: #24292f; }
                QTableWidget { background-color: #ffffff; color: #24292f; gridline-color: #d0d7de; border: none; }
                QHeaderView::section { background-color: #f6f8fa; color: #57606a; border: 1px solid #d0d7de; padding: 4px; font-weight: bold; }
                QListWidget { background-color: #ffffff; color: #24292f; border: 1px solid #d0d7de; }
                QLineEdit { background-color: #ffffff; color: #24292f; border: 1px solid #d0d7de; padding: 6px; border-radius: 4px; }
                QComboBox { background-color: #ffffff; color: #24292f; border: 1px solid #d0d7de; padding: 4px; border-radius: 4px; }
                QTextBrowser { background-color: #ffffff; color: #24292f; border: 1px solid #d0d7de; }
            """
            self.setStyleSheet(light_css)
        
        curr = self.tool_table.currentRow()
        if curr >= 0:
            self.display_tool_details(curr)

    def apply_initial_theme(self):
        QApplication.instance().setStyleSheet(self.get_dark_qss())

    def get_dark_qss(self):
        return """
            QMainWindow { background-color: #0d1117; color: #c9d1d9; }
            QWidget { background-color: #0d1117; color: #c9d1d9; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; }
            QLineEdit { background-color: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 9px 12px; color: #58a6ff; }
            QLineEdit:focus { border: 1px solid #58a6ff; background-color: #0d1117; }
            QListWidget { background-color: #161b22; border: 1px solid #30363d; border-radius: 6px; padding: 4px; outline: none; }
            QListWidget::item { padding: 8px 10px; border-radius: 4px; margin-bottom: 2px; border-left: 3px solid transparent; }
            QListWidget::item:selected { background-color: #1f6feb; color: #ffffff; border-left: 3px solid #58a6ff; }
            QListWidget::item:hover { background-color: #21262d; border-left: 3px solid #8b949e; }
            QTextBrowser { background-color: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 12px; color: #c9d1d9; }
            QPushButton { border-radius: 6px; padding: 8px 12px; font-weight: bold; border: 1px solid rgba(255, 255, 255, 0.1); }
            QPushButton:hover { border: 1px solid rgba(255, 255, 255, 0.3); }
            QSplitter::handle { background-color: #30363d; }
            QStatusBar { background-color: #161b22; color: #8b949e; border-top: 1px solid #30363d; font-size: 12px; padding: 4px; }
        """

    def get_light_qss(self):
        return """
            QMainWindow { background-color: #ffffff; color: #24292e; }
            QWidget { background-color: #ffffff; color: #24292e; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px; }
            QLineEdit { background-color: #f6f8fa; border: 1px solid #d1d5da; border-radius: 8px; padding: 9px 12px; color: #0366d6; }
            QLineEdit:focus { border: 1px solid #0366d6; background-color: #ffffff; }
            QListWidget { background-color: #f6f8fa; border: 1px solid #e1e4e8; border-radius: 6px; padding: 4px; outline: none; }
            QListWidget::item { padding: 8px 10px; border-radius: 4px; margin-bottom: 2px; border-left: 3px solid transparent; }
            QListWidget::item:selected { background-color: #0366d6; color: #ffffff; border-left: 3px solid #79b8ff; }
            QListWidget::item:hover { background-color: #e1e4e8; border-left: 3px solid #959da5; }
            QTextBrowser { background-color: #f6f8fa; border: 1px solid #e1e4e8; border-radius: 8px; padding: 12px; color: #24292e; }
            QPushButton { border-radius: 6px; padding: 8px 12px; font-weight: bold; border: 1px solid rgba(27, 31, 35, 0.15); background-color: #eff3f6; color: #24292e; }
            QPushButton:hover { background-color: #e6ebf1; }
            QSplitter::handle { background-color: #e1e4e8; }
            QStatusBar { background-color: #f6f8fa; color: #586069; border-top: 1px solid #e1e4e8; font-size: 12px; padding: 4px; }
        """
    def closeEvent(self, event):
        # --- 5. MADDE: KAPANIŞTA BOYUT VE KONUMU KAYDET ---
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        self.settings.setValue("favorites", list(self.favorite_tools))
        super().closeEvent(event)

    def run_tool_process(self):
        selected_row = self.tool_table.currentRow()
        if selected_row < 0:
            return
            
        name_item = self.tool_table.item(selected_row, 0)
        if not name_item:
            return
            
        tool_name = name_item.text().strip()
        
        # Arch Linux'taki en yaygın terminalleri sırayla arıyoruz
        terminals = ["alacritty", "kitty", "xfce4-terminal", "gnome-terminal", "konsole", "xterm"]
        selected_term = None
        
        for term in terminals:
            if subprocess.run(["which", term], capture_output=True).returncode == 0:
                selected_term = term
                break
                
        if not selected_term:
            self.log_browser.append("\n>> [HATA] Sistemde desteklenen bir terminal uygulaması bulunamadı!")
            return
            
        try:
            if selected_term in ["alacritty", "kitty", "xterm"]:
                cmd = [selected_term, "-e", "bash", "-c", f"{tool_name} --help; exec bash"]
            elif selected_term == "gnome-terminal":
                cmd = [selected_term, "--", "bash", "-c", f"{tool_name} --help; exec bash"]
            elif selected_term in ["xfce4-terminal", "konsole"]:
                cmd = [selected_term, "-e", f"bash -c '{tool_name} --help; exec bash'"]
            else:
                cmd = [selected_term, "-e", tool_name]
                
            # Programın KAPANMAMASI için start_new_session=True kullanılıyor
            subprocess.Popen(cmd, start_new_session=True)
            self.log_browser.append(f"\n>> [BİLGİ] '{tool_name}' aracı {selected_term} üzerinde başlatıldı.")
        except Exception as e:
            self.log_browser.append(f"\n>> [HATA] Araç başlatılamadı: {str(e)}")

    def get_package_details(self, tool_name):
        inst_ver = "Kurulu Değil"
        repo_ver = "Bilinmiyor"
        dl_size = "Bilinmiyor"
        inst_size = "Bilinmiyor"
        real_desc = ""
        url = "Bilinmiyor"
        
        try:
            # 1. Kurulu sürüm bilgisi (-Qi)
            cmd_qi = ["pacman", "-Qi", tool_name]
            res_qi = subprocess.run(cmd_qi, capture_output=True, text=True)
            if res_qi.returncode == 0:
                for line in res_qi.stdout.splitlines():
                    if line.startswith("Version") or line.startswith("Sürüm"):
                        inst_ver = line.split(":", 1)[1].strip()
                    elif line.startswith("Description") or line.startswith("Açıklama"):
                        real_desc = line.split(":", 1)[1].strip()
                    elif line.startswith("URL"):
                        url = line.split(":", 1)[1].strip()

            # 2. Depo bilgisi (-Si) (Kurulu değilse açıklamayı ve boyutları buradan alır)
            cmd_si = ["pacman", "-Si", tool_name]
            res_si = subprocess.run(cmd_si, capture_output=True, text=True)
            if res_si.returncode == 0:
                for line in res_si.stdout.splitlines():
                    if line.startswith("Version") or line.startswith("Sürüm"):
                        repo_ver = line.split(":", 1)[1].strip()
                    elif line.startswith("Download Size") or line.startswith("İndirme Boyutu"):
                        dl_size = line.split(":", 1)[1].strip()
                    elif line.startswith("Installed Size") or line.startswith("Kurulu Boyut"):
                        inst_size = line.split(":", 1)[1].strip()
                    elif not real_desc and (line.startswith("Description") or line.startswith("Açıklama")):
                        real_desc = line.split(":", 1)[1].strip()
                    elif url == "Bilinmiyor" and line.startswith("URL"):
                        url = line.split(":", 1)[1].strip()
                        
        except Exception:
            pass
            
        return inst_ver, repo_ver, dl_size, inst_size, real_desc, url

    def install_category_tools(self):
        selected_item = self.category_list.currentItem()
        if not selected_item:
            return
            
        raw_text = selected_item.text().strip()
        selected_cat = raw_text.split(" (")[0].strip().lower()
        
        if selected_cat == "tüm kategoriler":
            self.log_browser.append("\n>> [UYARI] 'Tüm Kategoriler' seçili iken 5000 aracı aynı anda kuramazsınız! Lütfen spesifik bir kategori seçin.")
            return

        # O kategorideki KURULU OLMAYAN araçları buluyoruz
        missing_tools = [
            t["name"] for t in self.tool_database 
            if t.get("category", "").strip().lower() == selected_cat and t["name"] not in self.installed_tools
        ]

        if not missing_tools:
            self.log_browser.append(f"\n>> [BİLGİ] '{selected_cat}' kategorisindeki tüm araçlar zaten sisteminizde kurulu.")
            return

        # Mevcut pkexec'li run_pacman_action mantığıyla toplu kurulumu başlatıyoruz
        cmd = ["pkexec", "pacman", "-S", "--noconfirm", "--needed"] + missing_tools
        
        self.log_browser.clear()
        self.log_browser.append(f">> [BİLGİ] '{selected_cat}' Kategorisi Kurulumu Başlatılıyor ({len(missing_tools)} araç)...\n")
        
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_pacman_output)
        self.process.readyReadStandardError.connect(self.read_pacman_output)
        self.process.finished.connect(lambda exit_code, status: self.on_pacman_finished(exit_code, missing_tools, f"'{selected_cat}' Kategorisi Kurulumu"))
        self.process.start(cmd[0], cmd[1:])

    def clear_search_filters(self):
        # 15. MADDE: Tüm arama ve üst filtreleri tek tıkla varsayılana döndür
        self.search_box.clear()
        if hasattr(self, "search_scope"):
            self.search_scope.setCurrentIndex(0)
        if hasattr(self, "status_filter"):
            self.status_filter.setCurrentIndex(0)
        self.filter_tools()

    def toggle_favorite(self):
        # 13. MADDE: Seçili aracı favorilere ekle / çıkar
        selected_row = self.tool_table.currentRow()
        if selected_row < 0:
            return
        tool_name = self.tool_table.item(selected_row, 0).text().strip()
        
        if tool_name in self.favorite_tools:
            self.favorite_tools.remove(tool_name)
            self.log_browser.append(f">> [FAVORİ] '{tool_name}' favorilerden çıkarıldı.")
        else:
            self.favorite_tools.add(tool_name)
            self.log_browser.append(f">> [FAVORİ] '{tool_name}' favorilere eklendi!")
            
        # Sol paneldeki "★ Favorilerim (Sayı)" metnini hemen güncelle
        if self.category_list.count() > 1:
            self.category_list.item(1).setText(f"★ Favorilerim ({len(self.favorite_tools)})")
        self.display_tool_details(selected_row)


    # =========================================================================
    # --- IV. GRUP: SİSTEM, TERMİNAL VE KLAVYE ENTEGRASYONU (16-20. MADDELER) ---
    # =========================================================================
    def refresh_tools(self):
        # F5 Kısayolu için: Araç listesini ve kurulu araçları yeniden yükler
        self.status_label.setText("Araç veritabanı yenileniyor...")
        self.load_tools()
        self.filter_tools()
        self.log_browser.append("\n>> [YENİLEME] Araç listesi ve durumlar başarıyla güncellendi.")
        
    def setup_shortcuts(self):
        # 20. MADDE: Klavye Kısayolları
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: self.search_box.setFocus())
        QShortcut(QKeySequence("Ctrl+T"), self, self.toggle_theme)
        QShortcut(QKeySequence("F5"), self, self.refresh_tools)
        QShortcut(QKeySequence("Ctrl+I"), self, self.run_pacman_action)

    def system_upgrade(self):
        # 16. MADDE: Tüm Sistemi ve BlackArch Depolarını Güncelle (pacman -Syu)
        self.log_browser.clear()
        self.log_browser.append(">> [SİSTEM] Genel sistem ve depo güncellemesi başlatılıyor (pacman -Syu)...\n")
        
        cmd = ["pkexec", "pacman", "-Syu", "--noconfirm"]
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_pacman_output)
        self.process.readyReadStandardError.connect(self.read_pacman_output)
        self.process.finished.connect(lambda code, status: self.on_pacman_finished(code, ["Sistem Güncellemesi"], "Genel Güncelleme"))
        self.process.start(cmd[0], cmd[1:])

    def create_desktop_shortcut(self):
        # 17. MADDE: Seçili araç için masaüstü .desktop dosyası üret
        selected_row = self.tool_table.currentRow()
        if selected_row < 0:
            return
        tool_name = self.tool_table.item(selected_row, 0).text().strip()
        
        desktop_dir = os.path.expanduser("~/Desktop")
        if not os.path.exists(desktop_dir):
            desktop_dir = os.path.expanduser("~/Masaüstü")
            
        file_path = os.path.join(desktop_dir, f"{tool_name}.desktop")
        
        content = f"""[Desktop Entry]
Name={tool_name}
Comment=BlackArch Tool - {tool_name}
Exec=bash -c "{tool_name} --help; exec bash"
Icon=utilities-terminal
Terminal=true
Type=Application
Categories=BlackArch;Security;
"""
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            os.chmod(file_path, 0o755)
            self.log_browser.append(f"\n>> [KISAYOL] '{tool_name}' için masaüstü kısayolu oluşturuldu: {file_path}")
        except Exception as e:
            self.log_browser.append(f"\n>> [HATA] Kısayol oluşturulamadı: {str(e)}")

    def export_installed_profile(self):
        # 18. MADDE: Kurulu araç listesini yedekle (Export)
        file_path, _ = QFileDialog.getSaveFileName(self, "Kurulu Araç Profilini Kaydet", os.path.expanduser("~"), "JSON Dosyaları (*.json)")
        if not file_path:
            return
        try:
            import json
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(list(self.installed_tools), f, indent=4)
            self.log_browser.append(f"\n>> [YEDEK] Kurulu araç profili başarıyla kaydedildi: {file_path}")
        except Exception as e:
            self.log_browser.append(f"\n>> [HATA] Yedekleme başarısız: {str(e)}")

    def import_installed_profile(self):
        # 18. MADDE: Yedeklenen profildeki araçları topluca kur (Import)
        file_path, _ = QFileDialog.getOpenFileName(self, "Araç Profilini Yükle", os.path.expanduser("~"), "JSON Dosyaları (*.json)")
        if not file_path:
            return
        try:
            import json
            with open(file_path, "r", encoding="utf-8") as f:
                tools_to_install = json.load(f)
            
            missing = [t for t in tools_to_install if t not in self.installed_tools]
            if not missing:
                self.log_browser.append("\n>> [BİLGİ] Yedek dosyasındaki tüm araçlar zaten kurulu.")
                return
                
            self.log_browser.clear()
            self.log_browser.append(f">> [PROFİL YÜKLEME] {len(missing)} yeni araç kuruluyor: {' '.join(missing)}\n")
            cmd = ["pkexec", "pacman", "-S", "--noconfirm", "--needed"] + missing
            self.process = QProcess(self)
            self.process.readyReadStandardOutput.connect(self.read_pacman_output)
            self.process.readyReadStandardError.connect(self.read_pacman_output)
            self.process.finished.connect(lambda code, status: self.on_pacman_finished(code, missing, "Profil Kurulumu"))
            self.process.start(cmd[0], cmd[1:])
        except Exception as e:
            self.log_browser.append(f"\n>> [HATA] Profil yüklenemedi: {str(e)}")

    

if __name__ == "__main__":
    app = QApplication(sys.argv)
    manager = BlackArchManager()
    manager.show()
    sys.exit(app.exec())