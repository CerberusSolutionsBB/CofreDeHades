"""Menu persistente do macOS. As ações voltam ao loop da janela Tk."""
import AppKit
import objc


class HadesMenuTarget(AppKit.NSObject):
    @objc.typedSelector(b"v@:@")
    def choose_(self, sender):
        self.actions[sender.tag()]()


class StatusMenu:
    def __init__(self, commands):
        self.target = HadesMenuTarget.alloc().init()
        self.target.actions = []
        menu = AppKit.NSMenu.alloc().initWithTitle_("Cofre de Hades")
        self.status = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Sincronização automática", None, "")
        menu.addItem_(self.status)
        for label, command in commands:
            if command is None:
                menu.addItem_(AppKit.NSMenuItem.separatorItem())
                continue
            item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                label, "choose:", "")
            item.setTarget_(self.target)
            item.setTag_(len(self.target.actions))
            self.target.actions.append(command)
            menu.addItem_(item)
        self.bar = AppKit.NSStatusBar.systemStatusBar()
        self.item = self.bar.statusItemWithLength_(AppKit.NSVariableStatusItemLength)
        self.item.button().setTitle_("Hades")
        self.item.button().setToolTip_("Cofre de Hades")
        self.item.setMenu_(menu)

    def add_login_option(self, callback, enabled):
        menu = self.item.menu()
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        self.login = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Iniciar ao entrar no Mac", "choose:", "")
        self.login.setTarget_(self.target)
        self.login.setTag_(len(self.target.actions))
        self.target.actions.append(callback)
        self.login.setState_(int(enabled))
        menu.addItem_(self.login)

    def update(self, text):
        self.status.setTitle_(text)

    def activate(self):
        AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def close(self):
        self.bar.removeStatusItem_(self.item)
        self.target.actions.clear()
