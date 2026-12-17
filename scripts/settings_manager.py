

from PyQt5.QtWidgets import (QMainWindow, QCheckBox,
                             QPushButton,
                             QVBoxLayout,
                             QMessageBox,
                             QInputDialog,
                             QDialog)
from PyQt5.QtGui import QIcon

from scripts.constants import APP_NAME, APP_PHOTO

from . import Settings


class SettingsDialog(QDialog):
    """Qt settings window for security, autolock, and local API access."""

    def __init__(self, db_manager, pman_uninit_class, parent: QMainWindow,
                 api_server=None):
        """Create the dialog with a fresh, uninitialized password-manager class.

        ```
        SettingsDialog(..., pman_uninit_class=PasswordManager, ...)
        ```
        """
        super().__init__(parent)
        self.setWindowIcon(QIcon(str(APP_PHOTO)))

        self.db = db_manager
        self.settings_manager = Settings(self.db)

        self.password_manager = pman_uninit_class
        # Keep the class so each password dialog can be a fresh instance.

        self.parent_app = parent
        self.api_server = api_server

        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Settings")
        self.setFixedSize(420, 320)

        main_layout = QVBoxLayout()
        # form_layout = QFormLayout()

        # -----------------------------
        # Password Fields
        # -----------------------------

        self.require_password = QCheckBox("Request Password at startup")
        self.require_password.setObjectName("require_password")

        gotten_setting = self.settings_manager.require_password

        if gotten_setting:
            self.require_password.setChecked(True)
        else:
            self.require_password.setChecked(False)

        self.require_password.clicked.connect(
            lambda: self.set_setting(self.require_password))

        main_layout.addWidget(self.require_password)

        self.autolock_app = QCheckBox(
            "Automatically lock app when you leave")
        self.autolock_app.setObjectName("autolock_app")
        self.autolock_app.hide()

        if self.require_password.isChecked():
            self.autolock_app.show()
        else:
            self.settings_manager.autolock_enabled = False
            self.autolock_app.hide()

        if not self.parent_app.is_premium_user():
            self.autolock_app.setText(
                f"{self.autolock_app.text()} (Premium)")

        gotten_setting = (
            self.settings_manager.autolock_enabled and self.parent_app.is_premium_user())
        if gotten_setting:
            self.autolock_app.setChecked(True)
        else:
            self.autolock_app.setChecked(False)

        self.autolock_app.clicked.connect(
            lambda: self.set_setting(self.autolock_app))

        self.warn_unprotected = QCheckBox("Warn me when unprotected")
        self.warn_unprotected.setObjectName("warn_unprotected")
        self.warn_unprotected.setToolTip(
            f"Warn me if my {APP_NAME} is not Password Protected.")

        gotten_setting = (self.settings_manager.warn_if_unprotected)
        if gotten_setting:
            self.warn_unprotected.setChecked(True)
        else:
            self.warn_unprotected.setChecked(False)

        self.warn_unprotected.clicked.connect(
            lambda: self.set_setting(self.warn_unprotected))

        main_layout.addWidget(self.warn_unprotected)
        main_layout.addWidget(self.autolock_app)

        # -----------------------------
        # Local API access
        # -----------------------------
        if self.api_server is not None:
            self.api_access_button = QPushButton("Manage Local API Access")
            self.api_access_button.clicked.connect(self.manage_api_access)
            main_layout.addWidget(self.api_access_button)

        # -----------------------------
        # Danger Zone
        # -----------------------------
        self.change_pass_button = QPushButton("Change Password")
        self.change_pass_button.clicked.connect(self.change_pass)
        main_layout.addWidget(self.change_pass_button)

        self.clear_notes_button = QPushButton("⚠ Clear All Notes")

        self.clear_notes_button.setStyleSheet("""
            QPushButton{
                background:#ffdddd;
                color:#990000;
                font-weight:bold;
                padding:10px;
            }

            QPushButton:hover{
                background:#ffbcbc;
            }
        """)

        self.clear_notes_button.clicked.connect(self.clear_all_notes)

        main_layout.addWidget(self.clear_notes_button)

        self.setLayout(main_layout)

    # =====================================================
    # Password
    # =====================================================
    def change_pass(self):
        lock = self.password_manager(
            self.db, self.settings_manager, change=True)
        lock.exec()

    def manage_autolock_setup(self):
        """Choose and persist the user's autolock interval."""
        self.autolock_mins = QInputDialog.getItem(
            self, "Autolock After", "Autolock After __ Minutes", ["3", "5", "10", "30", "50"], 1, False)

        # TODO: We can premiumize this editableness too
        # To allow them to set any time they want.

        if self.autolock_mins is not None:
            self.settings_manager.autolock_minutes = self.autolock_mins[0]
        else:
            # default is 5 mins
            self.settings_manager.autolock_minutes = 5

        self.settings_manager.autolock_enabled = True

    def manage_pass_request_at_startup(self):
        """Set up or remove the password prompt while preserving the vault DEK."""
        self.lock = self.password_manager(self.db, self.settings_manager)
        self.stored_pass_hash = self.lock.get_hashed()
        self.def_pass_hash = self.lock.pass_hash(self.lock.def_password)
        self.cannot_create_new_pass = (
            self.stored_pass_hash != self.def_pass_hash)

        if self.cannot_create_new_pass:
            self.lock = self.password_manager(
                self.db, self.settings_manager)
            self.lock.exec()
            if not self.lock.correct:
                self.require_password.setChecked(True)
                self.settings_manager.require_password = True
                return
            try:
                user_old_password = self.lock.password
                new_generated_password = self.lock.def_password  # very dangerous
                self.lock.save_changed(user_old_password,
                                       new_generated_password)
                del user_old_password
            except Exception as e:
                print(e)
        else:
            lock = self.password_manager(
                self.db, self.settings_manager, new=True, new_change=True)
            lock.exec()
            if not lock.correct:
                # user probably cancelled or some error
                self.settings_manager.require_password = False
            return

    def set_setting(self, widget: QPushButton | QCheckBox):
        """Persist the setting represented by the widget's object name."""
        obj_name = widget.objectName()

        if self.require_password.isChecked():
            self.autolock_app.show()
        else:
            self.autolock_app.hide()

        if isinstance(widget, QCheckBox):
            if "require_pass" in obj_name:
                if self.require_password.isChecked():
                    self.manage_pass_request_at_startup()
                    self.settings_manager.require_password = True
                else:
                    self.manage_pass_request_at_startup()
                    self.settings_manager.require_password = False
                    self.settings_manager.autolock_enabled = False

            elif "autolock" in obj_name:
                if self.autolock_app.isChecked():
                    # XXX: Locking this feature
                    if not self.parent_app.is_premium_user():
                        self.autolock_app.setChecked(False)
                        self.parent_app.prompt_buy()
                        return
                    
                    self.manage_autolock_setup()
                    # self.settings_manager.autolock_enabled = True

                    if self.settings_manager.is_first_run:
                        QMessageBox.information(
                            self, "Autolock Enabled", "When you don't engage with the app for a while, It will lock automatically.")
                        
                else:
                    self.settings_manager.autolock_enabled = False
                    QMessageBox.warning(
                        self, "Autolock Disabled", "Autolock Disabled. Just ensure you exit the app or lock the app manually.")

            elif "warn" in obj_name:
                self.settings_manager.warn_if_unprotected = self.warn_unprotected.isChecked()

        elif isinstance(widget, QPushButton):
            # print(f"Some button clicked {obj_name}")
            pass

    def refresh_ui(self):
        self.init_ui()

    def manage_api_access(self):
        """Issue or revoke scoped credentials for another local app."""
        clients = self.api_server.list_clients()
        actions = ["Issue new client token"]
        if clients:
            actions.append("Revoke client access")

        action, accepted = QInputDialog.getItem(
            self,
            "Local API Access",
            "Choose an action:",
            actions,
            0,
            False,
        )
        if not accepted:
            return

        if action == "Issue new client token":
            client_id, accepted = QInputDialog.getText(
                self,
                "New Local API Client",
                "Client name:",
            )
            if not accepted or not client_id.strip():
                return

            scope_options = [
                "Titles only (notes.titles)",
                "Titles and content (notes.titles, notes.read)",
                "AI search and read (notes.search, notes.read, vault.request_unlock)",
                "AI create and edit (notes.create, notes.update, notes.append)",
                "AI full access",
            ]
            scope_choice, accepted = QInputDialog.getItem(
                self,
                "Client Permissions",
                "Choose the minimum permission this app needs:",
                scope_options,
                0,
                False,
            )
            if not accepted:
                return

            scopes = ["notes.titles"]
            if scope_choice.startswith("Titles and content"):
                scopes.append("notes.read")
            elif scope_choice.startswith("AI search and read"):
                scopes = ["notes.search", "notes.read", "vault.request_unlock"]
            elif scope_choice.startswith("AI create and edit"):
                scopes = ["notes.create", "notes.update", "notes.append"]
            elif scope_choice == "AI full access":
                scopes = [
                    "notes.titles",
                    "notes.read",
                    "notes.search",
                    "notes.create",
                    "notes.update",
                    "notes.append",
                    "vault.request_unlock",
                ]

            try:
                token = self.api_server.issue_client_token(
                    client_id.strip(), scopes)
            except ValueError as error:
                QMessageBox.warning(self, "Cannot create client", str(error))
                return

            QMessageBox.information(
                self,
                "Client Token — Copy Now",
                "This token is shown once. Give it only to the approved local "
                "app; it cannot be recovered later.\n\n"
                f"Client: {client_id.strip()}\n"
                f"Token:\n{token}",
            )
            return

        labels = [
            f"{client['client_id']} ({', '.join(client['scopes'])})"
            for client in clients
        ]
        selected, accepted = QInputDialog.getItem(
            self,
            "Revoke Local API Client",
            "Choose a client:",
            labels,
            0,
            False,
        )
        if accepted:
            selected_index = labels.index(selected)
            client_id = clients[selected_index]["client_id"]
            self.api_server.revoke_client(client_id)
            QMessageBox.information(
                self,
                "Access Revoked",
                f"Access for {client_id} has been revoked.",
            )

    # =====================================================
    # Clear Notes
    # =====================================================

    def clear_all_notes(self):

        reply = QMessageBox.question(
            self,
            "Delete Everything?",
            (
                "This will permanently delete ALL notes.\n\n"
                "This action cannot be undone.\n\n"
                "Continue?"
            ),
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        reply = QMessageBox.question(
            self,
            "Final Confirmation",
            (
                "Are you absolutely sure?\n\n"
                f"Every note in your {APP_NAME} "
                "will be permanently erased."
            ),
            QMessageBox.Yes | QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        self.db.clear_database_notes()

        if self.parent_app is not None:

            self.parent_app.current_note_id = None
            # self.parent_app.viewer.clear()
            self.parent_app.refresh_notes_list()

        QMessageBox.information(
            self,
            "Completed",
            "All notes have been deleted."
        )

        # self.accept()
