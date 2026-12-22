# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Find records by FormID in Starfield plugins (.esm, .esp, .esl), for check --forms.

It reads the header of each record only (its type, size and FormID), never what is inside, and no names.

A FormID stored in a plugin starts with a number that says which file the record belongs to: one of the plugin's
masters, or the plugin itself. Full, medium and light masters are counted apart. A full master or plugin uses the top
byte (00, 01 ...), a medium one FD and the next byte, a light one FE and the next three digits. Tools write a
medium or light plugin's own records either way: with its own FD or FE number, or with a top byte past the full
masters.

The masters and the size rule (XXXX) are read as in sf-load-order's plugin_header.py (same author, MIT).
Standard library only. It never writes anything.
"""
import mmap
import os
import struct

EXTENSIONS = (".esm", ".esp", ".esl")
FLAG_LIGHT, FLAG_MEDIUM = 0x100, 0x400  # of a plugin's first record
FLAG_DELETED = 0x20  # of any other record
RECORD = struct.Struct("<4sIII")  # type, data size, flags, FormID; the whole record header is 24 bytes
HEADER = 24
# The record types that are placed in the world: what a script gets as an ObjectReference.
PLACED = {"REFR", "ACHR", "PGRE", "PMIS", "PARW", "PBAR", "PBEA", "PCON", "PFLA", "PHZD"}


def _script_records():
    """{lowercase script type: the record types an object of that type can come from}. Each row is what the script
    properties of the official plugins hold. A type they never use has no row, and a cast to it is not judged. A type
    also takes the records of the types that extend it (a Furniture is an Activator), and a record type that may belong
    to a row (SCOL, WTHR) is in it, so that it passes."""
    rows = """Activator ACTI FLOR FURN TACT; ActorBase NPC_; ActorValue AVIF; AffinityEvent AFFE; Armor ARMO; Book BOOK;
        Cell CELL; Challenge CHAL; CombatStyle CSTY; ConditionForm CNDF; Container CONT; Curve CURV; EffectShader EFSH;
        Explosion EXPL; Faction FACT; FormList FLST; Furniture FURN; GameplayOption GPOF; GlobalVariable GLOB;
        Hazard HAZD; Idle IDLE; ImageSpaceModifier IMAD; Key KEYM; Keyword KYWD LCRT; LeveledItem LVLI;
        LeveledSpaceshipBase LVLB; Location LCTN; LocationRefType LCRT; MagicEffect MGEF; Message MESG;
        MiscObject MISC COBJ KEYM; MovableStatic MSTT; MusicType MUSC; ObjectMod OMOD; Outfit OTFT; Package PACK;
        PackIn PKIN; Perk PERK; Potion ALCH; Projectile PROJ; Quest QUST; Race RACE; Resource IRES; Scene SCEN;
        SpaceshipBase GBFM; Spell SPEL; Static STAT MSTT SCOL; TerminalMenu TMLM; Topic DIAL; VisualEffect ARTO;
        VoiceType VTYP; Weapon WEAP; Weather WTHS WTHR; WwiseEvent WWED; Actor ACHR"""
    table = {row.split()[0].lower(): set(row.split()[1:]) for row in rows.split(";")}
    return {**table, "objectreference": PLACED, "spaceshipreference": PLACED}


SCRIPT_RECORDS = _script_records()


class PluginError(Exception):
    """The file is damaged or isn't a plugin."""


class NotInFolder(Exception):
    """The plugin, or a master it needs, isn't in the folder. args[0] is that file's name."""


def local_id(form_id, kind):
    """A FormID without its plugin part, for a full (F), medium (M) or light (L) plugin."""
    form_id &= 0xFFFFFFFF
    if kind == "L" and form_id >> 24 == 0xFE:
        return form_id & 0xFFF
    if kind == "M" and form_id >> 24 == 0xFD:
        return form_id & 0xFFFF
    return form_id & 0xFFFFFF


def read_header(path):
    """(kind, [master names], where the records start) from a plugin's first record."""
    with open(path, "rb") as f:
        head = f.read(HEADER)
        if len(head) < HEADER or head[:4] != b"TES4":
            raise PluginError(f"{path}: not a Starfield plugin (it doesn't start with a TES4 record)")
        _, size, flags, _ = RECORD.unpack_from(head)
        data = f.read(size)
    if len(data) < size:
        raise PluginError(f"{path}: the file ends early, inside its header (damaged or cut off)")
    masters, pos, big = [], 0, None
    while pos + 6 <= size:
        sig, n = struct.unpack_from("<4sH", data, pos)
        if big is not None:  # an XXXX entry holds the real size of the entry after it
            n, big = big, None
        body = data[pos + 6:pos + 6 + n]
        if sig == b"XXXX" and len(body) == 4:
            big = struct.unpack("<I", body)[0]
        elif sig == b"MAST":
            masters.append(body.rstrip(b"\0").decode("utf-8", "replace"))
        pos += 6 + n
    kind = "L" if flags & FLAG_LIGHT else "M" if flags & FLAG_MEDIUM else "F"
    return kind, masters, HEADER + size


class Plugins:
    """The plugins directly in one folder, such as the game's Data folder."""

    def __init__(self, folder):
        self.folder = folder
        self.files = {n.lower(): n for n in sorted(os.listdir(folder)) if n.lower().endswith(EXTENSIONS)}

    def path(self, name):
        if name.lower() not in self.files:
            raise NotInFolder(name)
        return os.path.join(self.folder, self.files[name.lower()])

    def find(self, name, form_ids):
        """{form_id: (record type, owner, deleted)} for the IDs that the plugin holds. owner is "" for the plugin's own
        record, or the full master whose record with that number it changes. deleted says whether the plugin marks the
        record as deleted. An ID that isn't there has no entry."""
        path = self.path(name)
        kind, masters, start = read_header(path)
        kinds = [read_header(self.path(m))[0] for m in masters]
        full = [m for m, k in zip(masters, kinds) if k == "F"]
        wanted = {}  # FormID as stored in the file -> [(form_id, owner)]
        for form_id in form_ids:
            local = local_id(form_id, kind)
            own = [len(full) << 24 | local]
            if kind == "L" and local <= 0xFFF:
                own.append(0xFE000000 | kinds.count("L") << 12 | local)
            if kind == "M" and local <= 0xFFFF:
                own.append(0xFD000000 | kinds.count("M") << 16 | local)
            for stored, owner in [(x, "") for x in own] + [(i << 24 | local, m) for i, m in enumerate(full)]:
                wanted.setdefault(stored, []).append((form_id, owner))
        found, left = {}, set(form_ids)
        with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            pos, end, mine = start, len(data), len(full) << 24
            while left and pos < end:
                if pos + HEADER > end:
                    raise PluginError(f"{path}: the file ends early at byte {pos} (damaged or cut off)")
                sig, size, flags, stored = RECORD.unpack_from(data, pos)
                pos += HEADER
                if sig == b"GRUP":  # a group's records follow its header
                    continue
                pos += size
                if mine < stored < 0xFD000000:  # past the full masters: the plugin's own
                    stored = mine | stored & 0xFFFFFF
                if stored in wanted:
                    for form_id, owner in wanted[stored]:
                        if not owner or form_id not in found:
                            found[form_id] = (sig.decode("ascii", "replace"), owner, bool(flags & FLAG_DELETED))
                        if not owner:
                            left.discard(form_id)
            if pos > end:
                raise PluginError(f"{path}: the last record runs past the end of the file (damaged or cut off)")
        return found
