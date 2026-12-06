"""Keep Windows keyboard conventions while sending keys to macOS."""

COMMAND = {0x11: 55, 0xA2: 55, 0xA3: 54, 0x5B: 55, 0x5C: 54}
CTRL = {0x11, 0xA2, 0xA3}
SHIFT = {0x10, 0xA0, 0xA1}
MODIFIERS = {54, 55, 56, 58, 59, 60, 61, 62}


class PCShortcuts:
    def __init__(self, keycodes):
        self.keycodes = keycodes
        self.pressed = set()
        self.mac_keys = {}
        self.consumed = set()

    @property
    def command_held(self):
        return not self.pressed.isdisjoint(COMMAND)

    def reset(self):
        self.pressed.clear()
        self.mac_keys.clear()
        self.consumed.clear()

    def _chord(self, modifiers, code):
        held = sorted(set(self.mac_keys.values()) & MODIFIERS)
        return [
            *((key, 0) for key in reversed(held)),
            *((key, 1) for key in modifiers), (code, 1), (code, 0),
            *((key, 0) for key in reversed(modifiers)),
            *((key, 1) for key in held),
        ]

    def translate(self, vk, pressed):
        was_pressed = vk in self.pressed
        if pressed:
            self.pressed.add(vk)
        else:
            self.pressed.discard(vk)

        if vk == 0x2C:
            # Some Windows keyboards send Print Screen as a release-only event.
            if (pressed and not was_pressed) or (not pressed and not was_pressed):
                return self._chord((59, 56, 55), 20)
            return []
        if vk in self.consumed:
            if not pressed:
                self.consumed.remove(vk)
            return []
        if pressed and not was_pressed:
            if vk == 0x53 and self.pressed & {0x5B, 0x5C} and self.pressed & SHIFT:
                self.consumed.add(vk)
                return self._chord((59, 56, 55), 21)
            if vk == 0x59 and self.pressed & CTRL:
                self.consumed.add(vk)
                return self._chord((55, 56), 6)
            if vk == 0x09 and self.pressed & CTRL:
                self.consumed.add(vk)
                modifiers = (59, 56) if self.pressed & SHIFT else (59,)
                return self._chord(modifiers, 48)
        if not pressed:
            code = self.mac_keys.pop(vk, None)
            return [(code, 0)] if code is not None and code not in self.mac_keys.values() else []
        code = COMMAND.get(vk, self.keycodes.get(vk))
        if code is None:
            return []
        if code in MODIFIERS and code in self.mac_keys.values():
            self.mac_keys[vk] = code
            return []
        self.mac_keys[vk] = code
        return [(code, 1)]
