"""Phase 4 regressions: persistence, checkpoints, statistics and bilingual UI."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame
from chessgame.engine import Move
from chessgame.game.session import GameConfig, GameSession
from chessgame.persistence.profile import ProfileStore, Profile, Preferences, record_finished, summarize
from chessgame.persistence.checkpoint import encode_session, decode_session
from chessgame.ui.desktop_controller import DesktopController
from chessgame.ui.desktop_renderer import DesktopRenderer, SIZE
from chessgame.ui.desktop_app import dispatch
from chessgame.ui.i18n import tr


def play_e4(state):
    state.select((4, 6))
    state.select((4, 4))


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = ProfileStore(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_preferences_setup_and_theme_survive_new_controller(self):
        state = DesktopController(self.store)
        state.set_preference("language", "en")
        state.set_preference("theme", "blue")
        state.set_preference("hints", False)
        state.set_preference("autosave", False)
        state.configure("mode", "local")
        state.set_time(2)
        other = DesktopController(self.store)
        self.assertEqual(other.preferences, Preferences("en","blue",False,False))
        self.assertEqual(other.config.mode, "local")
        self.assertEqual((other.config.seconds, other.config.increment), (600,5))

    def test_corrupted_profile_preserved_and_recovered(self):
        self.store.path.write_text("{broken", encoding="utf-8")
        profile = self.store.load()
        self.assertTrue(self.store.warning)
        self.assertEqual(profile.preferences, Preferences())
        backups = list(self.store.directory.glob("profile.corrupt-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "{broken")
        self.store.save(profile)
        self.assertEqual(self.store.load().preferences, Preferences())
        self.assertFalse(self.store.warning)

    def test_unknown_schema_not_overwritten(self):
        source = '{"version":99,"important":"preserve"}'
        self.store.path.write_text(source, encoding="utf-8")
        result = self.store.load()
        self.assertTrue(self.store.read_only)
        with self.assertRaises(OSError):
            self.store.save(result)
        self.assertEqual(self.store.path.read_text(encoding="utf-8"), source)

    def test_atomic_write_failure_leaves_previous_file(self):
        self.store.save(Profile())
        original = self.store.path.read_bytes()
        with patch("chessgame.persistence.profile.os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.store.save(Profile(Preferences(language="en")))
        self.assertEqual(self.store.path.read_bytes(), original)
        self.assertFalse(list(self.store.directory.glob(".profile-*")))

    def test_resume_timed_game_with_move_history_and_undo(self):
        state = DesktopController(self.store)
        state.configure("mode", "local")
        state.set_time(2)
        state.start()
        play_e4(state)
        state.select((4,1)); state.select((4,3))
        original = state.session.board.position_key()
        clock = dict(state.session.clock.remaining)
        game_id = state.game_id
        state.close()
        other = DesktopController(ProfileStore(self.folder.name))
        self.assertTrue(other.has_checkpoint)
        other.resume()
        self.assertEqual(other.game_id, game_id)
        self.assertEqual(other.session.board.position_key(), original)
        self.assertEqual([r.san for r in other.session.history], ["e4","e5"])
        self.assertTrue(other.session.clock.enabled)
        self.assertEqual(other.session.clock.active, "white")
        for color in ("white","black"):
            self.assertAlmostEqual(other.session.clock.remaining[color], clock[color], delta=0.5)
        other.undo()
        self.assertEqual(other.session.history[-1].san, "e4")
        self.assertEqual(other.session.board.turn, "black")
        other.close()

    def test_checkpoint_rejects_illegal_move_and_malformed_clock(self):
        session = GameSession()
        self.assertTrue(session.play(Move((4,6),(4,4))))
        snapshot = encode_session(session, "demo")
        snapshot["moves"][0]["target"] = [4, 2]
        with self.assertRaises(ValueError):
            decode_session(snapshot)
        snapshot = encode_session(session, "demo")
        snapshot["clock"]["white"] = float("nan")
        with self.assertRaises(ValueError):
            decode_session(snapshot)

    def test_resume_invalid_checkpoint_does_not_start_game(self):
        profile = Profile(checkpoint={"version":1, "game_id":"fake"})
        self.store.save(profile)
        state = DesktopController(self.store)
        state.resume()
        self.assertFalse(state.in_game)
        self.assertFalse(state.has_checkpoint)
        self.assertIn("inválida", state.notice)

    def test_autosave_disabled_but_stats_still_saved(self):
        state = DesktopController(self.store)
        state.set_preference("autosave", False)
        state.configure("mode", "local")
        state.start()
        play_e4(state)
        self.assertFalse(state.has_checkpoint)
        state.execute("resign")
        state.close()
        profile = self.store.load()
        self.assertIsNone(profile.checkpoint)
        self.assertEqual(summarize(profile)["total"], 1)

    def test_replacing_checkpoint_requires_confirmation(self):
        state = DesktopController(self.store)
        state.configure("mode","local")
        state.start()
        play_e4(state)
        state.menu()
        self.assertTrue(state.has_checkpoint)
        dispatch("start", state)
        self.assertEqual(state.confirm, "new")
        dispatch("cancel", state)
        self.assertTrue(state.has_checkpoint)
        dispatch("resume", state)
        self.assertEqual(state.session.history[0].san, "e4")

    def test_finished_result_counted_once_and_undo_removes(self):
        state = DesktopController(self.store)
        state.configure("mode","local")
        state.start()
        play_e4(state)
        # Black resigns after White's first move.
        state.execute("resign")
        state.update(); state.update(); state.persist(force=True)
        self.assertEqual(state.stats["total"], 1)
        self.assertEqual(state.stats["local"]["white"], 1)
        self.assertFalse(state.has_checkpoint)
        state.undo()
        self.assertEqual(state.stats["total"], 0)
        self.assertTrue(state.has_checkpoint)
        state.close()
        self.assertEqual(summarize(self.store.load())["total"],0)

    def test_imported_session_excluded_and_clear_requires_confirmation(self):
        state = DesktopController(self.store)
        state.start(GameSession(), tracked=False)
        state.execute("resign")
        state.menu()
        self.assertEqual(state.stats["total"],0)
        state.configure("mode","local")
        state.start()
        state.execute("resign")
        state.menu()
        self.assertEqual(state.stats["total"],1)
        state.set_page("stats")
        dispatch("clear_stats",state)
        self.assertEqual(state.confirm,"clear_stats")
        dispatch("cancel",state)
        self.assertEqual(state.stats["total"],1)
        dispatch("clear_stats",state); dispatch("confirm",state)
        self.assertEqual(state.stats["total"],0)
        self.assertEqual(summarize(self.store.load())["total"],0)

    def test_computer_win_loss_draw_are_human_relative(self):
        profile = Profile()
        for game_id, winner, difficulty, human in (
            ("a","black","easy","black"),("b","black","medium","white"),("c",None,"hard","white")
        ):
            session = GameSession(GameConfig(mode="computer",difficulty=difficulty,human_color=human))
            session.board.finish("recorded_result",winner)
            record_finished(profile,session,game_id)
            record_finished(profile,session,game_id)
        summary=summarize(profile)
        self.assertEqual(summary["computer"],{"games":3,"wins":1,"losses":1,"draws":1})
        self.assertEqual(summary["levels"]["hard"]["draws"],1)


class Phase4UITests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.screen=pygame.display.set_mode(SIZE)
        self.state=DesktopController()
        self.renderer=DesktopRenderer(self.screen)

    def tearDown(self):
        self.state.close()
        pygame.quit()

    def test_translation_static_and_dynamic(self):
        self.assertEqual(tr("en","Configurações"),"Settings")
        self.assertEqual(tr("en","{count} meio-lances",count=42),"42 half-moves")
        self.assertEqual(tr("pt","{color} venceram",color="Brancas"),"Brancas venceram")
        self.assertEqual(tr("en","Lance inválido ou ambíguo: e9"),"Invalid or ambiguous move: e9")

    def test_settings_switch_and_stats_render_with_real_pygame(self):
        self.assertTrue(self.renderer.draw_if_needed(self.state))
        dispatch("settings", self.state)
        dispatch("lang:en",self.state)
        dispatch("theme:wood",self.state)
        dispatch("hints:off",self.state)
        self.assertTrue(self.renderer.draw_if_needed(self.state))
        self.assertEqual(self.renderer.language,"en")
        self.assertEqual(self.renderer.theme,"wood")
        self.assertFalse(self.state.preferences.hints)
        self.assertFalse(self.renderer.draw_if_needed(self.state))
        dispatch("back",self.state);dispatch("stats",self.state)
        self.assertTrue(self.renderer.draw_if_needed(self.state))
        self.assertEqual(self.state.page,"stats")

    def test_source_smoke_verifies_real_profile_and_pgn(self):
        from chessgame.ui.smoke import run
        result=run()
        self.assertEqual(result["status"],"passed")
        self.assertIn("recovery",result["checks"])
