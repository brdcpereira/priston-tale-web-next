import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.compression import encode_compress  # noqa: E402
from server.item_info import ItemInfo  # noqa: E402


class ProtocolCommandTests(unittest.TestCase):
    def test_pack_unpack_command(self):
        packet = p.pack_command(
            p.SM_TRANSCODE_FAILCONNECT,
            lparam=-1,
            wparam=-2,
            sparam=3,
            eparam=4,
        )
        self.assertEqual(len(packet), p.SM_TRANS_COMMAND_SIZE)
        command = p.unpack_command(packet)
        self.assertEqual(command.size, 24)
        self.assertEqual(command.code, p.SM_TRANSCODE_FAILCONNECT)
        self.assertEqual(command.lparam, -1)
        self.assertEqual(command.wparam, -2)
        self.assertEqual(command.sparam, 3)
        self.assertEqual(command.eparam, 4)

    def test_unpack_command_too_short(self):
        with self.assertRaises(p.ProtocolError):
            p.unpack_command(b"\x00" * 23)

    def test_unpack_command_ex(self):
        packet = struct.pack(
            "<10i",
            40,
            p.SM_TRANSCODE_GETITEM,
            6,
            7,
            8,
            9,
            10,
            11,
            12,
            13,
        )
        command = p.unpack_command_ex(packet)
        self.assertEqual(command.size, 40)
        self.assertEqual(command.code, p.SM_TRANSCODE_GETITEM)
        self.assertEqual(command.lparam, 6)
        self.assertEqual(command.wparam, 7)
        self.assertEqual(command.sparam, 8)
        self.assertEqual(command.eparam, 9)
        self.assertEqual(command.lxparam, 10)
        self.assertEqual(command.wxparam, 11)
        self.assertEqual(command.sxparam, 12)
        self.assertEqual(command.exparam, 13)
        with self.assertRaises(p.ProtocolError):
            p.unpack_command_ex(b"\x00" * 39)

    def test_pack_version_packet(self):
        packet = p.pack_version_packet()
        command = p.unpack_command(packet)
        self.assertEqual(command.size, 24)
        self.assertEqual(command.code, p.SM_TRANSCODE_VERSION)
        self.assertEqual(command.wparam, p.SERVER_LIMIT_VERSION)
        self.assertEqual(command.lparam, 0)
        packet = p.pack_version_packet(200, player_count=7)
        command = p.unpack_command(packet)
        self.assertEqual((command.wparam, command.lparam), (200, 7))

    def test_pack_unpack_char_command(self):
        packet = p.pack_char_command(
            p.SM_TRANSCODE_GETRECORDDATA,
            lparam=10,
            wparam=11,
            sparam=12,
            name="Hero",
        )
        self.assertEqual(len(packet), p.SM_TRANS_CHAR_COMMAND_SIZE)
        command = p.unpack_char_command(packet)
        self.assertEqual(command.size, 52)
        self.assertEqual(command.code, p.SM_TRANSCODE_GETRECORDDATA)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (10, 11, 12))
        self.assertEqual(command.name, "Hero")
        with self.assertRaises(p.ProtocolError):
            p.unpack_char_command(b"\x00" * 51)

    def test_char_commands_wrap_unsigned_fields(self):
        for pack, unpack in (
            (p.pack_char_command, p.unpack_char_command),
            (p.pack_char_command2, p.unpack_char_command2),
        ):
            command = unpack(
                pack(
                    p.SM_TRANSCODE_GETRECORDDATA,
                    lparam=0xFFFFFFFF,
                    wparam=0x80000000,
                    sparam=0x7FFFFFFF,
                )
            )
            self.assertEqual(
                (
                    command.lparam & 0xFFFFFFFF,
                    command.wparam & 0xFFFFFFFF,
                    command.sparam & 0xFFFFFFFF,
                ),
                (0xFFFFFFFF, 0x80000000, 0x7FFFFFFF),
            )

    def test_pack_unpack_char_command2(self):
        packet = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO,
            lparam=1,
            wparam=2,
            sparam=3,
            user_id="player",
            name="secret",
        )
        self.assertEqual(len(packet), p.SM_TRANS_CHAR_COMMAND2_SIZE)
        command = p.unpack_char_command2(packet)
        self.assertEqual(command.size, 84)
        self.assertEqual(command.user_id, "player")
        self.assertEqual(command.name, "secret")
        self.assertEqual((command.lparam, command.wparam, command.sparam), (1, 2, 3))
        with self.assertRaises(p.ProtocolError):
            p.unpack_char_command2(b"\x00" * 83)

    def test_cstr_helpers_truncate_and_decode(self):
        encoded = p.encode_cstr("abcdef", 4)
        self.assertEqual(encoded, b"abc\x00")
        self.assertEqual(p.decode_cstr(encoded), "abc")
        self.assertEqual(p.decode_cstr(b"x\xff\x00tail"), "x\ufffd")
        with self.assertRaises(ValueError):
            p.encode_cstr("x", 0)


class ProtocolPacketEncodingTests(unittest.TestCase):
    def test_encode_decode_roundtrip(self):
        packet = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO,
            lparam=1,
            wparam=2,
            sparam=3,
            user_id="player",
            name="secret",
        )
        encoded = p.encode_packet(packet, key=0x1234, packet_count=0x10)
        self.assertEqual(len(encoded), len(packet) + 8)
        self.assertEqual(
            struct.unpack_from("<I", encoded, 4)[0] & 0xFFFF0000,
            p.SM_TRANSCODE_ENCODE_PACKET,
        )
        self.assertEqual(p.decode_packet(encoded), packet)

    def test_encode_decode_custom_xor(self):
        packet = p.pack_command(p.SM_TRANSCODE_FAILCONNECT, wparam=7)
        encoded = p.encode_packet(packet, key=0xBEEF, packet_count=0x22, pass_xor=0x33)
        self.assertEqual(p.decode_packet(encoded, pass_xor=0x33), packet)
        with self.assertRaises(p.ProtocolError):
            p.decode_packet(encoded)

    def test_decode_rejects_malformed_packets(self):
        packet = p.pack_command(p.SM_TRANSCODE_FAILCONNECT, wparam=7)
        encoded = bytearray(p.encode_packet(packet))
        with self.assertRaises(p.ProtocolError):
            p.decode_packet(b"\x00" * 15)
        bad_size = bytearray(encoded)
        struct.pack_into("<i", bad_size, 0, len(bad_size) + 1)
        with self.assertRaises(p.ProtocolError):
            p.decode_packet(bytes(bad_size))
        bad_checksum = bytearray(encoded)
        bad_checksum[4] ^= 0xFF
        with self.assertRaises(p.ProtocolError):
            p.decode_packet(bytes(bad_checksum))

    def test_encode_rejects_bad_packet(self):
        with self.assertRaises(p.ProtocolError):
            p.encode_packet(b"\x00" * 7)
        packet = bytearray(p.pack_command(p.SM_TRANSCODE_FAILCONNECT))
        struct.pack_into("<i", packet, 0, len(packet) + 1)
        with self.assertRaises(p.ProtocolError):
            p.encode_packet(bytes(packet))


class ProtocolCharacterListTests(unittest.TestCase):
    def setUp(self):
        self.summaries = [
            p.CharacterSummary(
                name=f"Char{i}",
                model_name=f"m{i}",
                model_name2=f"m2-{i}",
                job_code=1 + i,
                level=10 + i,
                brood=100 + i,
                armor_code=0,
                start_field=2,
                pos_x=1000 * i,
                pos_z=-2000 * i,
            )
            for i in range(2)
        ]

    def test_character_summary_roundtrip(self):
        summary = self.summaries[0]
        raw = summary.to_bytes()
        self.assertEqual(len(raw), 240)
        decoded = p.CharacterSummary.from_bytes(raw)
        self.assertEqual(decoded, summary)

    def test_character_summary_rejects_bad_temp(self):
        summary = self.summaries[0]
        bad = p.CharacterSummary(
            **{**summary.__dict__, "temp": (1, 2)}
        )
        with self.assertRaises(ValueError):
            bad.to_bytes()
        with self.assertRaises(p.ProtocolError):
            p.CharacterSummary.from_bytes(b"\x00" * 239)

    def test_user_char_info_packet(self):
        packet = p.pack_user_char_info("player", self.summaries)
        self.assertEqual(len(packet), p.TRANS_USERCHAR_INFO_SIZE)
        info = p.unpack_user_char_info(packet)
        self.assertEqual(info.size, 1484)
        self.assertEqual(info.code, p.SM_TRANSCODE_ID_SETUSERINFO)
        self.assertEqual(info.user_id, "player")
        self.assertEqual(info.play_user_count, 2)
        self.assertEqual(info.characters, tuple(self.summaries))

    def test_user_char_info_empty_and_limit(self):
        packet = p.pack_user_char_info("u", [])
        info = p.unpack_user_char_info(packet)
        self.assertEqual(info.play_user_count, 0)
        self.assertEqual(len(packet), p.TRANS_USERCHAR_INFO_SIZE)
        with self.assertRaises(ValueError):
            p.pack_user_char_info(
                "u", [self.summaries[0]] * (p.PLAY_CHAR_MAX + 1)
            )
        with self.assertRaises(p.ProtocolError):
            p.unpack_user_char_info(b"\x00" * (p.TRANS_USERCHAR_INFO_SIZE - 1))
        bad_count = bytearray(packet)
        struct.pack_into("<i", bad_count, 40, 7)
        with self.assertRaises(p.ProtocolError):
            p.unpack_user_char_info(bytes(bad_count))


class ProtocolServerListTests(unittest.TestCase):
    def test_pack_unpack_server_list(self):
        game = [
            p.ServerEndpoint("WebPT", "127.0.0.1", "10.0.0.1", "10.0.0.2"),
            p.ServerEndpoint("WebPT2", "127.0.0.2", "", "", port1=1234, port2=0, port3=0),
        ]
        clan = [
            p.ServerEndpoint(
                "Clan", "ingame", "ingame", "ingame",
                port1=80, port2=80, port3=80,
            )
        ]
        packet = p.pack_server_list(
            "WebPT",
            game,
            clan,
            server_time=123,
            clan_ticket=456,
            temp=7,
        )
        self.assertEqual(
            len(packet), p.TRANS_SERVER_LIST_SIZE - p.SERVER_INFO_SIZE * (8 - 3)
        )
        parsed = p.unpack_server_list(packet)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_SERVER_INFO)
        self.assertEqual(parsed.server_name, "WebPT")
        self.assertEqual(parsed.server_time, 123)
        self.assertEqual(parsed.clan_ticket, 456)
        self.assertEqual(parsed.temp, 7)
        self.assertEqual(parsed.clan_server_count, 1)
        self.assertEqual(parsed.server_count, 2)
        self.assertEqual(parsed.servers, tuple(game + clan))
        self.assertEqual(parsed.size, len(packet))

    def test_server_list_endpoint_roundtrip(self):
        endpoint = p.ServerEndpoint(
            "Clan", "a", "b", "c", 1, 2, 3, conn_state=9
        )
        raw = endpoint.to_bytes()
        self.assertEqual(len(raw), p.SERVER_INFO_SIZE)
        self.assertEqual(p.ServerEndpoint.from_bytes(raw), endpoint)
        with self.assertRaises(p.ProtocolError):
            p.ServerEndpoint.from_bytes(b"\x00" * 107)

    def test_server_list_limits_and_errors(self):
        with self.assertRaises(ValueError):
            p.pack_server_list("x", [p.ServerEndpoint("s", "", "", "")] * 9, [])
        empty = p.pack_server_list("x", [], [])
        self.assertEqual(len(empty), 44)
        with self.assertRaises(p.ProtocolError):
            p.unpack_server_list(b"\x00" * 43)
        truncated = p.pack_server_list(
            "x", [p.ServerEndpoint("s", "1", "2", "3")], []
        )[:-1]
        with self.assertRaises(p.ProtocolError):
            p.unpack_server_list(truncated)
        bad_counts = bytearray(empty)
        struct.pack_into("<i", bad_counts, 36, 9)
        with self.assertRaises(p.ProtocolError):
            p.unpack_server_list(bytes(bad_counts))

    def test_events_packet(self):
        on = p.unpack_command(p.pack_events_packet(True))
        self.assertEqual(on.code, p.SM_TRANSCODE_PT_EVENTS)
        self.assertEqual(on.wparam, 1)
        off = p.unpack_command(p.pack_events_packet(False))
        self.assertEqual(off.wparam, 0)


class ProtocolRecordTests(unittest.TestCase):
    def test_pack_unpack_record_chunk(self):
        packet = p.pack_record_chunk(
            p.SM_TRANSCODE_RECORDDATA,
            count=1,
            total=3,
            data=b"payload",
        )
        self.assertEqual(len(packet), 7 + 32)
        chunk = p.unpack_record_chunk(packet)
        self.assertEqual(chunk.size, 7 + 32)
        self.assertEqual(chunk.code, p.SM_TRANSCODE_RECORDDATA)
        self.assertEqual((chunk.count, chunk.total, chunk.trans_size), (1, 3, 7))
        self.assertEqual(chunk.data, b"payload")
        self.assertEqual(chunk.to_bytes(), packet)

    def test_record_chunk_errors(self):
        with self.assertRaises(ValueError):
            p.pack_record_chunk(
                p.SM_TRANSCODE_RECORDDATA,
                count=0,
                total=1,
                data=b"x" * (p.RECORD_CHUNK_SIZE + 1),
            )
        with self.assertRaises(p.ProtocolError):
            p.unpack_record_chunk(b"\x00" * 19)
        good = p.pack_record_chunk(
            p.SM_TRANSCODE_RECORDDATA, count=0, total=1, data=b"abc"
        )
        with self.assertRaises(p.ProtocolError):
            p.unpack_record_chunk(good[:22])
        bad_size = bytearray(good)
        struct.pack_into("<i", bad_size, 16, p.RECORD_CHUNK_SIZE + 1)
        with self.assertRaises(p.ProtocolError):
            p.unpack_record_chunk(bytes(bad_size))

    def test_record_chunks_sizes(self):
        record = p.build_record(size=16384, name="Hero")
        chunks = p.record_chunks(record)
        self.assertEqual([c.trans_size for c in chunks], [8160, 8160, 64])
        self.assertEqual([c.count for c in chunks], [0, 1, 2])
        self.assertEqual({c.total for c in chunks}, {3})
        self.assertEqual([c.size for c in chunks], [8192, 8192, 96])
        exact = p.build_record(size=8160, name="Hero")
        self.assertEqual([c.total for c in p.record_chunks(exact)], [1])
        small = p.build_record(size=8000, name="Hero")
        self.assertEqual([c.total for c in p.record_chunks(small)], [0])
        self.assertEqual(len(p.record_chunks(small)), 1)

    def test_record_chunks_errors(self):
        with self.assertRaises(p.ProtocolError):
            p.record_chunks(b"\x00" * 7)
        bad = bytearray(p.build_record(size=1000, name="x"))
        struct.pack_into("<i", bad, 0, 0)
        with self.assertRaises(p.ProtocolError):
            p.record_chunks(bytes(bad))
        struct.pack_into("<i", bad, 0, 1001)
        with self.assertRaises(p.ProtocolError):
            p.record_chunks(bytes(bad))

    def test_record_assembler_roundtrip(self):
        record = p.build_record(size=16384, name="Hero")
        assembler = p.RecordAssembler()
        result = None
        for chunk in p.record_chunks(record):
            result = assembler.feed(chunk)
        assert result is not None
        self.assertEqual((result or b"")[: len(record)], record)
        self.assertEqual(len(result or b""), p.TRANS_RECORD_DATA_SIZE)
        self.assertEqual(assembler._last_part, 0)
        self.assertFalse(assembler._started)

    def test_record_assembler_errors_and_reset(self):
        chunks = p.record_chunks(p.build_record(size=9000, name="Hero"))
        assembler = p.RecordAssembler()
        with self.assertRaises(p.ProtocolError):
            assembler.feed(chunks[1])
        assembler.reset()
        with self.assertRaises(p.ProtocolError):
            assembler.feed(p.RecordChunk(1, 0, -1, 1, 1, b"x"))
        with self.assertRaises(p.ProtocolError):
            assembler.feed(
                p.RecordChunk(1, 0, 0, 1, p.RECORD_CHUNK_SIZE + 1, b"x")
            )
        with self.assertRaises(p.ProtocolError):
            assembler.feed(p.RecordChunk(1, 0, 100, 1, 1, b"x"))

        wrong_code = bytearray(p.build_record(size=500, name="Hero"))
        struct.pack_into("<i", wrong_code, 4, 123)
        chunk = p.RecordChunk(1, 0, 0, 0, len(wrong_code), bytes(wrong_code))
        with self.assertRaises(p.ProtocolError):
            assembler.feed(chunk)

        assembler.reset()
        bad_size = bytearray(p.build_record(size=500, name="Hero"))
        struct.pack_into("<i", bad_size, 0, p.TRANS_RECORD_DATA_SIZE + 1)
        chunk = p.RecordChunk(1, 0, 0, 0, len(bad_size), bytes(bad_size))
        with self.assertRaises(p.ProtocolError):
            assembler.feed(chunk)

        assembler.reset()
        with self.assertRaises(p.ProtocolError):
            assembler.feed(p.RecordChunk(1, 0, 1, 1, 1, b"x"))

    def test_split_packets(self):
        a = p.pack_command(1)
        b = p.pack_command(2)
        stream = a + b + b"\x10\x00\x00\x00"
        packets, rest = p.split_packets(stream)
        self.assertEqual(packets, [a, b])
        self.assertEqual(rest, b"\x10\x00\x00\x00")
        self.assertEqual(p.split_packets(b"\x01\x02"), ([], b"\x01\x02"))
        with self.assertRaises(p.ProtocolError):
            p.split_packets(struct.pack("<i", 4))
        with self.assertRaises(p.ProtocolError):
            p.split_packets(struct.pack("<i", 20), max_packet_size=10)

    def test_build_parse_record_and_save_time(self):
        record = p.build_record(
            size=20000,
            name="Hero",
            model_name="m1",
            model_name2="m2",
            job_code=3,
            level=12,
            brood=7,
            start_field=4,
            pos_x=111,
            pos_z=-222,
            object_serial=0x12345678,
            money=999,
            save_time=555,
        )
        self.assertEqual(len(record), 20000)
        header = p.parse_record_header(record)
        self.assertEqual(header.size, 20000)
        self.assertEqual(header.code, p.SM_TRANSCODE_RECORDDATA)
        self.assertEqual(header.header, "RC 1.50")
        self.assertEqual(header.name, "Hero")
        self.assertEqual(header.model_name, "m1")
        self.assertEqual(header.model_name2, "m2")
        self.assertEqual(header.object_serial, 0x12345678)
        self.assertEqual(header.job_code, 3)
        self.assertEqual(header.level, 12)
        self.assertEqual(header.money, 999)
        self.assertEqual(header.brood, 7)
        self.assertEqual(header.start_field, 4)
        self.assertEqual(header.pos_x, 111)
        self.assertEqual(header.pos_z, -222)
        self.assertEqual(header.save_time, 555)
        mutable = bytearray(record)
        p.set_record_save_time(mutable, 777)
        self.assertEqual(p.parse_record_header(bytes(mutable)).save_time, 777)
        with self.assertRaises(p.ProtocolError):
            p.set_record_save_time(bytearray(10), 1)
        with self.assertRaises(p.ProtocolError):
            p.parse_record_header(b"\x00" * 579)

    def test_record_state_point_and_budget(self):
        record = p.build_record(size=20000, name="Hero", state_point=42)
        self.assertEqual(p.parse_record_header(record).state_point, 42)
        self.assertEqual(p.state_point_budget(1, 0), 99)
        self.assertEqual(p.state_point_budget(10, 0), 144)
        self.assertEqual(p.state_point_budget(80, 0), 494)
        self.assertEqual(p.quest_state_points(30, 1), 5)
        self.assertEqual(p.quest_state_points(55, 2), 0)
        self.assertEqual(p.quest_state_points(70, 4), 5)
        self.assertEqual(p.quest_state_points(80, 8), 5)
        self.assertEqual(p.quest_state_points(80, 64), 2)
        self.assertEqual(p.quest_state_points(100, 64), 42)
        self.assertEqual(p.quest_state_points(90, 128), 3)
        self.assertEqual(p.quest_state_points(100, 128), 33)
        self.assertEqual(
            p.quest_state_points(80, 1 | 4 | 8 | 64), 17
        )
        self.assertEqual(p.state_point_budget(80, 1 | 4 | 8 | 64), 511)
        self.assertEqual(
            p.state_point_budget(100, 1 | 4 | 8 | 64 | 128), 684
        )
        self.assertEqual(p.state_point_budget(0, 0), 99)

    def test_record_header_attributes(self):
        record = p.build_record(
            size=20000,
            strength=11,
            spirit=12,
            talent=13,
            dexterity=14,
            health=15,
            life=21,
            life_max=22,
            mana=23,
            mana_max=24,
            stamina=25,
            stamina_max=26,
            weight=27,
            weight_max=28,
            potion_space=29,
        )
        header = p.parse_record_header(record)
        self.assertEqual(
            (
                header.strength,
                header.spirit,
                header.talent,
                header.dexterity,
                header.health,
            ),
            (11, 12, 13, 14, 15),
        )
        self.assertEqual(
            (
                header.life,
                header.life_max,
                header.mana,
                header.mana_max,
                header.stamina,
                header.stamina_max,
                header.weight,
                header.weight_max,
                header.potion_space,
            ),
            (21, 22, 23, 24, 25, 26, 27, 28, 29),
        )

    def test_parse_record_items(self):
        def make_item(code, head, position, count):
            info = ItemInfo()
            info.set_code(code)
            info.set_name(f"Item {code:08x}")
            info.set(60, "<i", 5)
            info.set(64, "<i", 100)
            info.set(72, "<i", 2)
            info.seal(head)
            raw = bytearray(p.RECORD_ITEM_SIZE)
            struct.pack_into("<4i", raw, 0, count, 3, 4, position)
            raw[16:] = info.to_bytes()
            return bytes(raw)

        first = make_item(0x04030100, 111, 11, 2)
        second = make_item(0x01010100, 222, 1, 1)
        blob = encode_compress(first) + encode_compress(second)
        record = bytearray(p.build_record(size=20000, name="Hero"))
        struct.pack_into("<i", record, p.RECORD_ITEM_COUNT_OFFSET, 2)
        struct.pack_into("<i", record, p.RECORD_ITEM_DATA_SIZE_OFFSET, len(blob))
        record[p.RECORD_ITEM_DATA_OFFSET : p.RECORD_ITEM_DATA_OFFSET + len(blob)] = blob
        items = p.parse_record_items(bytes(record))
        self.assertEqual(len(items), 2)
        self.assertEqual(
            (
                items[0].item_count,
                items[0].x,
                items[0].y,
                items[0].position,
            ),
            (2, 3, 4, 11),
        )
        self.assertEqual(
            (
                items[0].code,
                items[0].head,
                items[0].price,
                items[0].weight,
                items[0].name,
            ),
            (0x04030100, 111, 100, 5, "Item 04030100"),
        )
        self.assertEqual(
            (items[1].code, items[1].head, items[1].position),
            (0x01010100, 222, 1),
        )
        self.assertEqual(p.parse_record_items(b"\x00" * 1800), ())

    def test_replace_record_items_roundtrip_and_errors(self):
        info = ItemInfo()
        info.set_code(0x04030100)
        info.set_name("Potion")
        info.set(60, "<i", 1)
        info.set(64, "<i", 25)
        info.seal(111)
        item = p.RecordItem(
            item_count=2,
            x=0,
            y=0,
            position=0,
            info=info.to_bytes(),
            code=0x04030100,
            head=111,
            checksum=0,
            price=25,
            weight=1,
            name="Potion",
        )
        record = p.build_record(size=20000, name="Hero")
        record = p.append_record_item(record, item)
        record = p.append_record_item(
            record, p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=0,
                info=info.to_bytes(),
                code=0x04030100,
                head=222,
                checksum=0,
                price=25,
                weight=1,
                name="Potion",
            )
        )
        self.assertEqual(len(p.parse_record_items(record)), 2)
        reduced = p.replace_record_items(
            record,
            (
                p.RecordItem(
                    item_count=1,
                    x=0,
                    y=0,
                    position=0,
                    info=item.info,
                    code=item.code,
                    head=item.head,
                    checksum=item.checksum,
                    price=item.price,
                    weight=item.weight,
                    name=item.name,
                ),
            ),
        )
        items = p.parse_record_items(reduced)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].item_count, 1)
        self.assertEqual(items[0].head, 111)
        self.assertEqual(p.parse_record_items(p.replace_record_items(reduced, ())), ())
        bad = bytearray(record)
        struct.pack_into("<i", bad, p.RECORD_ITEM_COUNT_OFFSET, 999)
        with self.assertRaises(p.ProtocolError):
            p.replace_record_items(bytes(bad), ())
        bad = bytearray(record)
        struct.pack_into("<i", bad, p.RECORD_ITEM_DATA_SIZE_OFFSET, 999999)
        with self.assertRaises(p.ProtocolError):
            p.replace_record_items(bytes(bad), ())
        with self.assertRaises(ValueError):
            p.replace_record_items(record, (item,) * (p.RECORD_ITEM_MAX + 1))

    def test_parse_record_items_errors(self):
        record = bytearray(p.build_record(size=20000, name="Hero"))
        struct.pack_into("<i", record, p.RECORD_ITEM_COUNT_OFFSET, 201)
        with self.assertRaises(p.ProtocolError):
            p.parse_record_items(bytes(record))
        record = bytearray(p.build_record(size=20000, name="Hero"))
        struct.pack_into("<i", record, p.RECORD_ITEM_COUNT_OFFSET, 1)
        struct.pack_into("<i", record, p.RECORD_ITEM_DATA_SIZE_OFFSET, 4)
        struct.pack_into("<i", record, p.RECORD_ITEM_DATA_OFFSET, 4)
        with self.assertRaises(p.ProtocolError):
            p.parse_record_items(bytes(record))

    def test_parse_throw_items(self):
        record = bytearray(p.build_record(size=20000, name="Hero"))
        struct.pack_into("<i", record, p.RECORD_THROW_ITEM_COUNT_OFFSET, 2)
        struct.pack_into(
            "<3I", record, p.RECORD_THROW_ITEMS_OFFSET, 0x01010100, 7, 8
        )
        struct.pack_into(
            "<3I",
            record,
            p.RECORD_THROW_ITEMS_OFFSET + p.THROW_ITEM_INFO_SIZE,
            0x04020100,
            9,
            10,
        )
        self.assertEqual(
            p.parse_throw_items(bytes(record)),
            (
                p.ThrownItem(0x01010100, 7, 8),
                p.ThrownItem(0x04020100, 9, 10),
            ),
        )
        self.assertEqual(
            p.parse_throw_items(
                bytes(p.build_record(size=20000, name="Hero"))
            ),
            (),
        )

    def test_parse_throw_items_errors(self):
        for count in (-1, p.THROW_ITEM_INFO_MAX + 1):
            record = bytearray(p.build_record(size=20000, name="Hero"))
            struct.pack_into(
                "<i", record, p.RECORD_THROW_ITEM_COUNT_OFFSET, count
            )
            with self.assertRaises(p.ProtocolError):
                p.parse_throw_items(bytes(record))
        with self.assertRaises(p.ProtocolError):
            p.parse_throw_items(b"\x00" * 10)

    def test_append_record_item(self):
        record = p.build_record(size=20000, name="Hero")
        info = ItemInfo()
        info.set_code(0x01010100)
        info.set_name("Stone Axe")
        info.set(60, "<i", 5)
        info.set(64, "<i", 60)
        info.seal(7)
        item = p.RecordItem(
            item_count=2,
            x=3,
            y=4,
            position=1,
            info=info.to_bytes(),
            code=0x01010100,
            head=7,
            checksum=999,
            price=60,
            weight=5,
            name="Stone Axe",
        )
        patched = p.append_record_item(record, item)
        parsed = p.parse_record_items(patched)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(
            (
                parsed[0].item_count,
                parsed[0].x,
                parsed[0].y,
                parsed[0].position,
            ),
            (2, 3, 4, 1),
        )
        self.assertEqual(parsed[0].info, info.to_bytes())
        self.assertEqual(p.parse_record_items(record), ())

    def test_append_record_item_errors(self):
        item = p.RecordItem(
            item_count=1,
            x=0,
            y=0,
            position=0,
            info=b"",
            code=1,
            head=1,
            checksum=1,
            price=1,
            weight=1,
            name="",
        )
        record = bytearray(p.build_record(size=20000, name="Hero"))
        struct.pack_into("<i", record, p.RECORD_ITEM_COUNT_OFFSET, p.RECORD_ITEM_MAX)
        with self.assertRaises(p.ProtocolError):
            p.append_record_item(bytes(record), item)
        record = bytearray(p.build_record(size=20000, name="Hero"))
        struct.pack_into(
            "<i",
            record,
            p.RECORD_ITEM_DATA_SIZE_OFFSET,
            len(record) - p.RECORD_ITEM_DATA_OFFSET,
        )
        with self.assertRaises(p.ProtocolError):
            p.append_record_item(bytes(record), item)
        with self.assertRaises(ValueError):
            p.append_record_item(
                p.build_record(size=20000, name="Hero"),
                p.RecordItem(
                    item_count=1,
                    x=0,
                    y=0,
                    position=0,
                    info=b"x" * (p.RECORD_ITEM_SIZE - 15),
                    code=1,
                    head=1,
                    checksum=1,
                    price=1,
                    weight=1,
                    name="",
                ),
            )

    def test_build_record_size_validation(self):
        with self.assertRaises(ValueError):
            p.build_record(size=100)
        with self.assertRaises(ValueError):
            p.build_record(size=p.TRANS_RECORD_DATA_SIZE + 1)

    def test_record_vitals_read_as_unsigned(self):
        record = bytearray(p.build_record(name="Hero"))
        struct.pack_into("<2h", record, p.CHAR_LIFE_OFFSET, 25000, -25536)
        struct.pack_into("<2h", record, p.CHAR_MANA_OFFSET, -1, -2)
        struct.pack_into("<2h", record, p.CHAR_STAMINA_OFFSET, -3, -4)
        struct.pack_into("<2h", record, p.CHAR_WEIGHT_OFFSET, -5, -6)
        header = p.parse_record_header(bytes(record))
        self.assertEqual((header.life, header.life_max), (25000, 40000))
        self.assertEqual((header.mana, header.mana_max), (65535, 65534))
        self.assertEqual(
            (header.stamina, header.stamina_max), (65533, 65532)
        )
        self.assertEqual((header.weight, header.weight_max), (65531, 65530))
        self.assertEqual(p.vital_value(-1), p.VITAL_MAX)

    def test_get_speed_sum(self):
        self.assertEqual(p.get_speed_sum(""), 0)
        self.assertEqual(p.get_speed_sum("Ab"), 0x420200C5)
        self.assertEqual(p.get_speed_sum("aB"), p.get_speed_sum("Ab"))
        self.assertEqual(p.get_speed_sum(b"Ab"), p.get_speed_sum("Ab"))

    def test_login_safe_key(self):
        key_fallback = p.login_safe_key(0x12345678, char_name="Hero")
        self.assertEqual(key_fallback, 0xFB6A072C)
        key_explicit = p.login_safe_key(
            0x12345678, speed_sum_code=0x11223344, char_name="Hero"
        )
        self.assertEqual(key_explicit, 0xAC9479EC)
        self.assertEqual(p.login_safe_key(0, char_name=""), 0)


class RecordSkillTests(unittest.TestCase):
    def test_parse_skills(self):
        record = p.build_record(
            skill_points=(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0, 1, 2, 3, 4),
            tier5_points=(5, 6, 7, 8),
        )
        skills = p.parse_record_skills(record)
        self.assertEqual(skills.points[1:5], (1, 2, 3, 4))
        self.assertEqual(skills.tier5, (5, 6, 7, 8))
        self.assertEqual(skills.regular, sum(skills.points[1:13]))
        self.assertEqual(
            skills.elite,
            skills.points[0]
            + sum(skills.points[13:16])
            + sum(skills.tier5),
        )

    def test_parse_skills_short_record(self):
        with self.assertRaises(p.ProtocolError):
            p.parse_record_skills(b"\x00" * 100)

    def test_build_record_rejects_extra_skill_points(self):
        with self.assertRaises(ValueError):
            p.build_record(skill_points=(0,) * (p.RECORD_SKILL_COUNT + 1))
        with self.assertRaises(ValueError):
            p.build_record(tier5_points=(0,) * (p.RECORD_SKILL5_COUNT + 1))

    def test_per_skill_cap(self):
        skills = p.RecordSkills(
            points=(0, 11) + (0,) * 14, tier5=(0, 0, 0, 0)
        )
        issues = p.skill_point_issues(1000, skills)
        self.assertIn("skill[1]=11>10", issues)
        tier5 = p.RecordSkills(
            points=(0,) * 16, tier5=(0, 0, 9, 10)
        )
        self.assertEqual(p.skill_point_issues(1000, tier5), ())

    def test_regular_budget_by_level(self):
        points = (0, 2) + (0,) * 14
        skills = p.RecordSkills(points=points, tier5=())
        self.assertEqual(
            p.skill_point_issues(10, skills),
            ("skill points 2>1",),
        )
        self.assertEqual(p.skill_point_issues(12, skills), ())
        self.assertEqual(
            p.skill_point_issues(9, skills),
            ("skill points 2>0",),
        )

    def test_elite_budget_by_level(self):
        skills = p.RecordSkills(
            points=(1,) + (0,) * 15, tier5=(1, 0, 0, 0)
        )
        self.assertEqual(
            p.skill_point_issues(60, skills),
            ("elite points 2>1",),
        )
        self.assertEqual(p.skill_point_issues(62, skills), ())
        self.assertEqual(
            p.skill_point_issues(58, skills),
            ("elite points 2>0",),
        )

    def test_quest_skill_bonus(self):
        self.assertEqual(p.quest_skill_points(54, 0xFF), 0)
        self.assertEqual(p.quest_skill_points(55, 2), 1)
        self.assertEqual(p.quest_skill_points(80, 2 | 4 | 8), 4)
        skills = p.RecordSkills(
            points=(0, 10, 10, 4) + (0,) * 12, tier5=()
        )
        self.assertEqual(
            p.skill_point_issues(55, skills),
            ("skill points 24>23",),
        )
        self.assertEqual(
            p.skill_point_issues(55, skills, level_quest_log=2), ()
        )


class ProtocolInGamePacketTests(unittest.TestCase):
    @staticmethod
    def player_info_packet(
        *,
        name="Hero",
        model="m1",
        model2="m2",
        serial=77,
        outer_serial=0,
        x=10,
        y=20,
        z=30,
        ax=1,
        ay=2,
        az=3,
        state=4,
        class_clan=123,
        job=5,
        level=40,
    ):
        data = bytearray(504)
        struct.pack_into("<ii", data, 0, 504, p.SM_TRANSCODE_PLAYERINFO)
        data[8:40] = p.encode_cstr(name, 32)
        data[40:104] = p.encode_cstr(model, 64)
        data[104:164] = p.encode_cstr(model2, 60)
        struct.pack_into("<I", data, 8 + 160, serial)
        struct.pack_into("<i", data, 8 + 164, class_clan)
        struct.pack_into("<I", data, 8 + 180, job)
        struct.pack_into("<i", data, 8 + 184, level)
        struct.pack_into(
            "<I7i", data, 8 + p.SM_CHAR_INFO_SIZE,
            outer_serial, x, y, z, ax, ay, az, state,
        )
        return bytes(data)

    def test_parse_player_info(self):
        info = p.parse_player_info(self.player_info_packet())
        self.assertEqual(info.size, 504)
        self.assertEqual(info.code, p.SM_TRANSCODE_PLAYERINFO)
        self.assertEqual(info.name, "Hero")
        self.assertEqual(info.model_name, "m1")
        self.assertEqual(info.model_name2, "m2")
        self.assertEqual(info.object_serial, 77)
        self.assertEqual(info.class_clan, 123)
        self.assertEqual(info.job_code, 5)
        self.assertEqual(info.level, 40)
        self.assertEqual((info.x, info.y, info.z), (10, 20, 30))
        self.assertEqual((info.ax, info.ay, info.az), (1, 2, 3))
        self.assertEqual(info.state, 4)
        with self.assertRaises(p.ProtocolError):
            p.parse_player_info(b"\x00" * 503)

    def test_parse_process_info(self):
        raw = struct.pack(
            "<iiII", 32, p.SM_TRANSCODE_PROCESSINFO,
            0x11223344, 0x55667788,
        ) + b"game.exe\x00tail"
        info = p.parse_process_info(raw)
        self.assertEqual(info.size, 32)
        self.assertEqual(info.code, p.SM_TRANSCODE_PROCESSINFO)
        self.assertEqual(info.dw_ip, 0x11223344)
        self.assertEqual(info.object_serial, 0x55667788)
        self.assertEqual(info.message, "game.exe")
        with self.assertRaises(p.ProtocolError):
            p.parse_process_info(b"\x00" * 15)

    def test_parse_using_items(self):
        data = bytearray(p.TRANS_USINGITEM_SIZE)
        struct.pack_into(
            "<iii", data, 0, p.TRANS_USINGITEM_SIZE,
            p.SM_TRANSCODE_INVEN_POSITION, 2,
        )
        struct.pack_into("<I8h", data, 12, 0x1111, 1, 2, 3, 4, 5, 6, 7, 8)
        struct.pack_into(
            "<I8h", data, 32, 0x2222, 9, 10, 11, 12, 13, 14, 15, 16
        )
        parsed = p.parse_using_items(bytes(data))
        self.assertEqual(parsed.size, p.TRANS_USINGITEM_SIZE)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_INVEN_POSITION)
        self.assertEqual(len(parsed.items), 2)
        self.assertEqual(parsed.items[0].code, 0x1111)
        self.assertEqual(parsed.items[0].performance, (1, 2, 3, 4, 5, 6, 7, 8))
        entry = p.UsingItem(0x3333, (1, -2, 3, 4, 5, 6, 7, 8))
        self.assertEqual(entry.to_bytes(), struct.pack("<I8h", 0x3333, 1, -2, 3, 4, 5, 6, 7, 8))
        with self.assertRaises(p.ProtocolError):
            p.parse_using_items(b"\x00" * 11)
        bad_count = bytearray(data)
        struct.pack_into("<i", bad_count, 8, p.TRANS_USINGITEM_MAX + 1)
        with self.assertRaises(p.ProtocolError):
            p.parse_using_items(bytes(bad_count))
        truncated = bytearray(data)
        struct.pack_into("<i", truncated, 8, 2)
        with self.assertRaises(p.ProtocolError):
            p.parse_using_items(bytes(truncated[:31]))

    def test_to_signed32(self):
        self.assertEqual(p.to_signed32(0), 0)
        self.assertEqual(p.to_signed32(0x7FFFFFFF), 0x7FFFFFFF)
        self.assertEqual(p.to_signed32(0x80000000), -0x80000000)
        self.assertEqual(p.to_signed32(0xFFFFFFFF), -1)
        self.assertEqual(p.to_signed32(0x100000001), 1)

    def test_pack_put_item(self):
        item = ItemInfo().to_bytes()
        packet = p.pack_put_item(item, 1, 2, 3, (4, 5, 6, 7))
        self.assertEqual(len(packet), p.TRANS_ITEMINFO_SIZE)
        self.assertEqual(
            struct.unpack_from("<2i", packet, 0),
            (p.TRANS_ITEMINFO_SIZE, p.SM_TRANSCODE_PUTITEM),
        )
        self.assertEqual(packet[8:540], item)
        self.assertEqual(
            struct.unpack_from("<7i", packet, 540),
            (1, 2, 3, 4, 5, 6, 7),
        )
        with self.assertRaises(ValueError):
            p.pack_put_item(b"\x00" * 531)
        with self.assertRaises(ValueError):
            p.pack_put_item(item, se_codes=(1,))

    def test_parse_get_item(self):
        head = 0x40000001
        checksum = 0xDEADBEEF
        money = 12345
        eparam = money ^ p.SM_TRANSCODE_GETITEM ^ checksum
        packet = struct.pack(
            "<10i",
            40,
            p.SM_TRANSCODE_GETITEM,
            p.to_signed32(head),
            p.to_signed32(0x05010100),
            p.to_signed32(checksum),
            p.to_signed32(eparam),
            0,
            0,
            0,
            0,
        )
        command = p.parse_get_item(packet)
        self.assertEqual(command.code, 0x05010100)
        self.assertEqual(command.head, head)
        self.assertEqual(command.checksum, checksum)
        self.assertEqual(command.money, money)
        with self.assertRaises(p.ProtocolError):
            p.parse_get_item(
                struct.pack(
                    "<10i",
                    40,
                    p.SM_TRANSCODE_PUTITEM,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                )
            )

    def test_pack_play_items(self):
        packet = p.pack_play_items(
            [
                p.PlayItem(
                    item_code=0x05010100, x=1, y=2, z=3, name="10"
                ),
                p.PlayItem(item_code=0x04020100, x=4, y=5, z=6),
            ]
        )
        size, code, state, count = struct.unpack_from("<4i", packet, 0)
        self.assertEqual(code, p.SM_TRANSCODE_PLAYITEM)
        self.assertEqual((state, count), (1, 2))
        self.assertEqual(size, len(packet))
        self.assertEqual(size, 16 + p.TRANS_ITEM_SIZE * 2)
        self.assertEqual(
            struct.unpack_from("<6i", packet, 16),
            (1, 0, 0x05010100, 1, 2, 3),
        )
        self.assertEqual(packet[16 + 24 : 16 + 88].rstrip(b"\x00"), b"10")
        self.assertEqual(struct.unpack_from("<i", packet, 16 + 88)[0], 0)
        self.assertEqual(
            struct.unpack_from("<6i", packet, 16 + p.TRANS_ITEM_SIZE)[:3],
            (1, 0, 0x04020100),
        )
        with self.assertRaises(ValueError):
            p.pack_play_items(
                [p.PlayItem(1, 0, 0, 0)] * (p.TRANS_ITEM_MAX + 1)
            )

    def test_parse_action_item(self):
        packet = struct.pack(
            "<7i", 28, p.SM_TRANSCODE_PUTITEM, 0, 10, 20, 30, 0
        )
        action = p.parse_action_item(packet)
        self.assertEqual((action.x, action.y, action.z), (10, 20, 30))
        self.assertEqual(action.stage_area, 0)
        with self.assertRaises(p.ProtocolError):
            p.parse_action_item(b"\x00" * 27)
        with self.assertRaises(p.ProtocolError):
            p.parse_action_item(
                struct.pack(
                    "<7i", 24, p.SM_TRANSCODE_PUTITEM, 0, 0, 0, 0, 0
                )
            )
        with self.assertRaises(p.ProtocolError):
            p.parse_action_item(
                struct.pack(
                    "<7i", 28, p.SM_TRANSCODE_GETITEM, 0, 0, 0, 0, 0
                )
            )

    def test_parse_throw_item(self):
        info = ItemInfo()
        info.set_code(0x04020100)
        head = 123
        checksum = info.seal(head)
        data = (
            struct.pack(
                "<2i",
                p.TRANS_ITEMINFO_SIZE,
                p.SM_TRANSCODE_THROWITEM,
            )
            + info.to_bytes()
            + struct.pack("<7i", 1, 2, 3, 4, 5, 6, 7)
        )
        thrown = p.parse_throw_item(data)
        self.assertEqual(thrown.item, info.to_bytes())
        self.assertEqual(thrown.item_code, 0x04020100)
        self.assertEqual(thrown.item_head, head)
        self.assertEqual(thrown.item_checksum, checksum)
        self.assertEqual((thrown.x, thrown.y, thrown.z), (1, 2, 3))
        self.assertEqual(thrown.se_codes, (4, 5, 6, 7))
        with self.assertRaises(p.ProtocolError):
            p.parse_throw_item(b"\x00" * (p.TRANS_ITEMINFO_SIZE - 1))
        with self.assertRaises(p.ProtocolError):
            p.parse_throw_item(
                struct.pack(
                    "<2i",
                    p.TRANS_ITEMINFO_SIZE,
                    p.SM_TRANSCODE_PUTITEM,
                )
                + b"\x00" * (p.TRANS_ITEMINFO_SIZE - 8)
            )

    @staticmethod
    def play_data_packet(
        *,
        buffs=(),
        play_buff_count=None,
        extra=b"",
        size=None,
        object_serial=0x12345678,
        target=0x87654321,
        start_posi=5,
        hp=(123, 456),
        auto_char_code=0xDEADBEEF,
        area=(7, -1),
        update_info=b"\x01\x02\x03\x04",
        event_info=b"\x05\x06\x07\x08",
    ):
        count = len(buffs) if play_buff_count is None else play_buff_count
        if size is None:
            size = (
                p.TRANS_PLAYDATA_SIZE
                + p.TRANS_PLAYBUFF_SIZE * len(buffs)
                + len(extra)
            )
        data = bytearray(
            struct.pack(
                "<iiIIii2hI2h4s4s",
                size,
                p.SM_TRANSCODE_TRANSPLAYDATA,
                object_serial,
                target,
                count,
                start_posi,
                hp[0],
                hp[1],
                auto_char_code,
                area[0],
                area[1],
                update_info,
                event_info,
            )
        )
        for buff in buffs:
            data.extend(
                struct.pack(
                    "<iiiiI4h4hI",
                    buff["buff_count"],
                    buff["x"],
                    buff["y"],
                    buff["z"],
                    buff["frame"],
                    *buff["angle"],
                    *buff["stick_items"],
                    buff["target_serial"],
                )
            )
        data.extend(extra)
        return bytes(data)

    def test_parse_play_data(self):
        buff1 = {
            "buff_count": 0,
            "x": 10,
            "y": -20,
            "z": 30,
            "frame": 0xFFFF0000,
            "angle": (1, -2, 3, 4),
            "stick_items": (5, -6, 7, 8),
            "target_serial": 0x11111111,
        }
        buff2 = {
            "buff_count": 15,
            "x": 100,
            "y": 200,
            "z": 300,
            "frame": 0x12345678,
            "angle": (9, 10, 11, 12),
            "stick_items": (13, 14, 15, 16),
            "target_serial": 0x22222222,
        }
        extra = b"\xAA" * 64
        packet = self.play_data_packet(
            buffs=(buff1, buff2), extra=extra, area=(12, -1)
        )
        self.assertEqual(
            len(packet),
            p.TRANS_PLAYDATA_SIZE + p.TRANS_PLAYBUFF_SIZE * 2 + 64,
        )
        parsed = p.parse_play_data(packet)
        self.assertEqual(parsed.size, len(packet))
        self.assertEqual(parsed.code, p.SM_TRANSCODE_TRANSPLAYDATA)
        self.assertEqual(parsed.object_serial, 0x12345678)
        self.assertEqual(parsed.target, 0x87654321)
        self.assertEqual(parsed.play_buff_count, 2)
        self.assertEqual(parsed.start_posi, 5)
        self.assertEqual(parsed.hp, (123, 456))
        self.assertEqual(parsed.auto_char_code, 0xDEADBEEF)
        self.assertEqual(parsed.area, (12, -1))
        self.assertEqual(parsed.update_info, b"\x01\x02\x03\x04")
        self.assertEqual(parsed.event_info, b"\x05\x06\x07\x08")
        self.assertIsInstance(parsed.update_info, bytes)
        self.assertIsInstance(parsed.event_info, bytes)
        self.assertEqual(len(parsed.buffs), 2)
        first = parsed.buffs[0]
        self.assertEqual(first.buff_count, 0)
        self.assertEqual((first.x, first.y, first.z), (10, -20, 30))
        self.assertEqual(first.frame, 0xFFFF0000)
        self.assertEqual(first.angle, (1, -2, 3, 4))
        self.assertEqual(first.stick_items, (5, -6, 7, 8))
        self.assertEqual(first.target_serial, 0x11111111)
        self.assertEqual(parsed.buffs[1].x, 100)
        self.assertEqual(parsed.buffs[1].target_serial, 0x22222222)
        self.assertEqual(parsed.extra, extra)

    def test_parse_play_data_minimum_and_errors(self):
        parsed = p.parse_play_data(self.play_data_packet())
        self.assertEqual(parsed.play_buff_count, 0)
        self.assertEqual(parsed.buffs, ())
        self.assertEqual(parsed.extra, b"")
        with self.assertRaises(p.ProtocolError):
            p.parse_play_data(b"\x00" * 43)
        with self.assertRaises(p.ProtocolError):
            p.parse_play_data(self.play_data_packet(play_buff_count=-1))
        with self.assertRaises(p.ProtocolError):
            p.parse_play_data(
                self.play_data_packet(
                    play_buff_count=p.TRANS_PLAYDATA_MAX_BUFFS
                )
            )
        with self.assertRaises(p.ProtocolError):
            p.parse_play_data(self.play_data_packet(play_buff_count=1))

    def test_parse_total_exp_money(self):
        values = (
            p.TRANS_TOTAL_EXPMONEY_SIZE,
            p.SM_TRANSCODE_CHECK_EXPMONEY,
            1000,
            2,
            3000,
            4000,
            5000,
            6,
            7000,
            0x11223344,
            -0x11223344,
        )
        parsed = p.parse_total_exp_money(struct.pack("<11i", *values))
        self.assertEqual(parsed.size, 44)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_CHECK_EXPMONEY)
        self.assertEqual(parsed.input_money, 1000)
        self.assertEqual(parsed.money_counter, 2)
        self.assertEqual(
            (parsed.total_x, parsed.total_y, parsed.total_z),
            (3000, 4000, 5000),
        )
        self.assertEqual(parsed.exp_counter, 6)
        self.assertEqual(parsed.input_exp, 7000)
        self.assertEqual(parsed.total1, 0x11223344)
        self.assertEqual(parsed.total2, -0x11223344)
        with self.assertRaises(p.ProtocolError):
            p.parse_total_exp_money(b"\x00" * 43)

    def test_clan_web_request_and_reply_parts(self):
        url = b"/ServerMain/isClanMember.asp?userid=player\x00"
        request = p.pack_clan_web(p.SM_TRANSCODE_CLAN_WEBREQ, 42, url)
        self.assertEqual(len(request), (24 + len(url) + 3) & ~3)
        parsed = p.parse_clan_web(request)
        self.assertEqual(parsed.size, len(request))
        self.assertEqual(parsed.code, p.SM_TRANSCODE_CLAN_WEBREQ)
        self.assertEqual(parsed.req_id, 42)
        self.assertEqual((parsed.total, parsed.offset), (0, 0))
        self.assertEqual(parsed.length, len(url))
        self.assertEqual(parsed.data, url)

        payload = b"x" * (p.CLAN_WEB_DATA_MAX * 2 + 7)
        parts = p.pack_clan_web_parts(
            p.SM_TRANSCODE_CLAN_WEBREPLY, 7, payload
        )
        self.assertEqual(len(parts), 3)
        rebuilt = bytearray()
        for index, part in enumerate(parts):
            parsed_part = p.parse_clan_web(part)
            self.assertEqual(parsed_part.size, len(part))
            self.assertEqual(parsed_part.code, p.SM_TRANSCODE_CLAN_WEBREPLY)
            self.assertEqual(parsed_part.req_id, 7)
            self.assertEqual(parsed_part.total, len(payload))
            self.assertEqual(parsed_part.offset, len(rebuilt))
            rebuilt.extend(parsed_part.data)
            expected_len = (
                p.CLAN_WEB_DATA_MAX
                if index < len(parts) - 1
                else len(payload) - p.CLAN_WEB_DATA_MAX * 2
            )
            self.assertEqual(len(parsed_part.data), expected_len)
        self.assertEqual(bytes(rebuilt), payload)

        empty = p.pack_clan_web_parts(p.SM_TRANSCODE_CLAN_WEBREPLY, 9, b"")
        self.assertEqual(len(empty), 1)
        self.assertEqual(len(empty[0]), 24)
        parsed_empty = p.parse_clan_web(empty[0])
        self.assertEqual((parsed_empty.total, parsed_empty.length), (0, 0))
        self.assertEqual(parsed_empty.data, b"")

    def test_clan_web_errors(self):
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(b"\x00" * 23)
        with self.assertRaises(ValueError):
            p.pack_clan_web(1, 1, b"x" * (p.CLAN_WEB_DATA_MAX + 1))

    def test_clan_update_command(self):
        packet = p.pack_clan_update(0x12345678)
        self.assertEqual(len(packet), p.SM_TRANS_COMMAND_SIZE)
        command = p.unpack_command(packet)
        self.assertEqual(command.code, p.SM_TRANSCODE_CLAN_UPDATE)
        self.assertEqual(command.wparam, 0x12345678)
        self.assertEqual(
            (command.lparam, command.sparam, command.eparam), (0, 0, 0)
        )
        wrapped = p.unpack_command(p.pack_clan_update(0x1FFFFFFFF))
        self.assertEqual(wrapped.wparam & 0xFFFFFFFF, 0xFFFFFFFF)
        with self.assertRaises(ValueError):
            p.pack_clan_web(1, 1, b"abc", total=2)
        with self.assertRaises(ValueError):
            p.pack_clan_web(1, 1, b"abc", total=3, offset=-1)
        malformed = bytearray(p.pack_clan_web(1, 1, b"abc", total=3))
        struct.pack_into("<i", malformed, 0, 16)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(bytes(malformed))
        malformed = bytearray(p.pack_clan_web(1, 1, b"abc", total=3))
        struct.pack_into("<i", malformed, 0, p.TRANS_CLAN_WEB_SIZE + 1)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(bytes(malformed))
        malformed = bytearray(p.pack_clan_web(1, 1, b"abc", total=3))
        struct.pack_into("<i", malformed, 20, p.CLAN_WEB_DATA_MAX + 1)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(bytes(malformed))
        malformed = bytearray(p.pack_clan_web(1, 1, b"abc", total=3))
        struct.pack_into("<i", malformed, 20, 25)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(bytes(malformed))
        malformed = bytearray(p.pack_clan_web(1, 1, b"abc", total=3))
        struct.pack_into("<i", malformed, 12, -1)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(bytes(malformed))
        malformed = bytearray(p.pack_clan_web(1, 1, b"abc", total=3))
        struct.pack_into("<i", malformed, 16, -1)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(bytes(malformed))
        truncated = p.pack_clan_web(1, 1, b"abc", total=3)[:-1]
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_web(truncated)
        with self.assertRaises(ValueError):
            p.pack_clan_web(1, 1, b"", total=0, offset=1)


    @staticmethod
    def _clan_mark_bmp():
        data = bytearray(p.CLAN_MARK_FILE_SIZE)
        data[0:2] = b"BM"
        struct.pack_into("<I", data, 10, 54)
        struct.pack_into("<I", data, 14, 40)
        struct.pack_into("<ii", data, 18, 32, 32)
        struct.pack_into("<HH", data, 26, 1, 24)
        struct.pack_into("<I", data, 30, 0)
        return bytes(data)

    def test_clan_mark_packet_and_validation(self):
        mark = self._clan_mark_bmp()
        self.assertTrue(p.is_valid_clan_mark_bmp(mark))
        packet = p.pack_clan_mark(p.SM_TRANSCODE_CLAN_MARKUP, mark)
        self.assertEqual(len(packet), p.TRANS_CLAN_MARK_HEADER_SIZE + len(mark))
        parsed = p.parse_clan_mark(packet)
        self.assertEqual(parsed.size, len(packet))
        self.assertEqual(parsed.code, p.SM_TRANSCODE_CLAN_MARKUP)
        self.assertEqual(parsed.length, p.CLAN_MARK_FILE_SIZE)
        self.assertEqual(parsed.data, mark)

        max_packet = p.pack_clan_mark(
            p.SM_TRANSCODE_CLAN_MARKUP, b"x" * p.CLAN_MARK_DATA_MAX
        )
        parsed_max = p.parse_clan_mark(max_packet)
        self.assertEqual(parsed_max.size, p.TRANS_CLAN_MARK_SIZE)
        self.assertEqual(parsed_max.length, p.CLAN_MARK_DATA_MAX)

        for offset, value in (
            (0, b"XM"),
            (10, 53),
            (14, 41),
            (18, 31),
            (22, 33),
            (26, 2),
            (28, 32),
            (30, 1),
        ):
            bad = bytearray(mark)
            if isinstance(value, bytes):
                bad[offset:offset + len(value)] = value
            elif offset in (26, 28):
                struct.pack_into("<H", bad, offset, value)
            else:
                struct.pack_into("<I", bad, offset, value)
            self.assertFalse(p.is_valid_clan_mark_bmp(bytes(bad)))
        self.assertFalse(p.is_valid_clan_mark_bmp(mark[:-1]))

    def test_clan_mark_errors(self):
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_mark(b"\x00" * 11)
        with self.assertRaises(ValueError):
            p.pack_clan_mark(1, b"x" * (p.CLAN_MARK_DATA_MAX + 1))
        for offset, value in ((0, 11), (0, p.TRANS_CLAN_MARK_SIZE + 1), (8, -1)):
            malformed = bytearray(p.pack_clan_mark(1, b"abc"))
            struct.pack_into("<i", malformed, offset, value)
            with self.assertRaises(p.ProtocolError):
                p.parse_clan_mark(bytes(malformed))
        malformed = bytearray(p.pack_clan_mark(1, b"abc"))
        struct.pack_into("<i", malformed, 8, 4)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_mark(bytes(malformed))
        malformed = bytearray(p.pack_clan_mark(1, b"abc"))
        struct.pack_into("<i", malformed, 0, 16)
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_mark(bytes(malformed))
        truncated = p.pack_clan_mark(1, b"abc")[:-1]
        with self.assertRaises(p.ProtocolError):
            p.parse_clan_mark(truncated)

    def test_play_position_roundtrip_and_errors(self):
        packet = p.pack_play_position(
            p.SM_TRANSCODE_POSITION,
            area=0xFFFFFFFE,
            x=-100,
            y=200,
            z=-300,
            life=75,
            life_max=100,
        )
        self.assertEqual(len(packet), p.TRANS_PLAY_POS_SIZE)
        parsed = p.parse_play_position(packet)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_POSITION)
        self.assertEqual(parsed.area, 0xFFFFFFFE)
        self.assertEqual((parsed.x, parsed.y, parsed.z), (-100, 200, -300))
        self.assertEqual((parsed.life, parsed.life_max), (75, 100))
        wrapped = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, life=-25536, life_max=-1
        )
        wrapped_parsed = p.parse_play_position(wrapped)
        self.assertEqual(
            (wrapped_parsed.life, wrapped_parsed.life_max),
            (40000, 65535),
        )
        with self.assertRaises(p.ProtocolError):
            p.parse_play_position(b"\x00" * 27)
        malformed = bytearray(packet)
        struct.pack_into("<i", malformed, 0, 24)
        with self.assertRaises(p.ProtocolError):
            p.parse_play_position(bytes(malformed))

    def test_attack_damage_parse_and_errors(self):
        data = bytearray(p.TRANS_ATTACK_DAMAGE_SIZE)
        struct.pack_into(
            "<iiIII",
            data,
            0,
            p.TRANS_ATTACK_DAMAGE_SIZE,
            p.SM_TRANSCODE_ATTACK_DAMAGE,
            0x11223344,
            100,
            200,
        )
        struct.pack_into("<5i", data, 20, 1, 2, 3, 4, 5)
        struct.pack_into("<2h", data, 40, 7, 9)
        struct.pack_into("<2h", data, 48, 1, 2)
        struct.pack_into("<iIi", data, 52, 6, 123, 8)
        struct.pack_into("<I", data, 68, 0xAABBCCDD)
        struct.pack_into("<h", data, 72, -1)
        parsed = p.parse_attack_damage(bytes(data))
        self.assertEqual((parsed.attacker, parsed.target), (100, 200))
        self.assertEqual((parsed.x, parsed.y, parsed.z), (1, 2, 3))
        self.assertEqual((parsed.power_low, parsed.power_high), (7, 9))
        self.assertEqual((parsed.skill_code, parsed.attack_count), (6, 8))
        self.assertEqual(parsed.weapon_code, 0xAABBCCDD)
        self.assertEqual(parsed.area, -1)
        with self.assertRaises(p.ProtocolError):
            p.parse_attack_damage(b"\x00" * 91)
        bad_size = bytearray(data)
        struct.pack_into("<i", bad_size, 0, 80)
        with self.assertRaises(p.ProtocolError):
            p.parse_attack_damage(bytes(bad_size))
        bad_code = bytearray(data)
        struct.pack_into("<i", bad_code, 4, 1)
        with self.assertRaises(p.ProtocolError):
            p.parse_attack_damage(bytes(bad_code))

    def test_chat_message_packet_and_errors(self):
        packet = p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "hello")
        self.assertEqual(len(packet), 8 + 5 + 1)
        self.assertEqual(struct.unpack_from("<i", packet, 0)[0], len(packet))
        parsed = p.parse_chat_message(packet)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_CHATMESSAGE)
        self.assertEqual(parsed.message, b"hello")
        binary = p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, b"a\xffb")
        self.assertEqual(p.parse_chat_message(binary).message, b"a\xffb")
        empty = p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE)
        self.assertEqual(p.parse_chat_message(empty).message, b"")
        with self.assertRaises(ValueError):
            p.pack_chat_message(1, b"x" * (p.CHAT_MESSAGE_MAX + 1))
        with self.assertRaises(p.ProtocolError):
            p.parse_chat_message(b"\x00" * 7)
        with self.assertRaises(p.ProtocolError):
            p.parse_chat_message(
                struct.pack("<ii", 7, p.SM_TRANSCODE_CHATMESSAGE)
            )
        with self.assertRaises(p.ProtocolError):
            p.parse_chat_message(
                struct.pack("<ii", p.TRANS_CHATMESSAGE_SIZE + 1, 1)
            )
        with self.assertRaises(p.ProtocolError):
            p.parse_chat_message(p.pack_chat_message(1, "abc")[:-1])
        too_long = struct.pack("<ii", 8 + p.CHAT_MESSAGE_MAX + 1, 1)
        too_long += b"x" * (p.CHAT_MESSAGE_MAX + 1)
        with self.assertRaises(p.ProtocolError):
            p.parse_chat_message(too_long)


if __name__ == "__main__":
    unittest.main()
