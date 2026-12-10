import asyncio
import random
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

from fake_arm1 import make_handler
import line_controller
from line_controller import CmdError, LineController
from mega_bridge_v3 import Bridge


class FakeArmV27Test(unittest.IsolatedAsyncioTestCase):
    def handler(self, speed=0):
        args = SimpleNamespace(speed=speed, pick_fail=0.0, estop_resume=True)
        return make_handler(args, random.Random(1))

    async def test_hold_resume_and_explicit_place(self):
        arm = self.handler()
        status, data, error = await arm("pick", {"cell": [0, 0], "hold": True})
        self.assertEqual((status, error, data["holding"]), ("done", None, True))

        await arm("estop", {})
        status, data, error = await arm("reset", {})
        self.assertEqual((status, error, data),
                         ("done", None, {"resume": "hold", "holding": True, "placed": False}))

        status, data, error = await arm("pick", {"cell": [0, 0], "hold": True, "resume": True})
        self.assertEqual((status, error, data["holding"]), ("done", None, True))
        status, data, error = await arm("place", {})
        self.assertEqual((status, error, data["placed"]), ("done", None, True))

    async def test_missing_and_required_resume_errors(self):
        arm = self.handler()
        status, _, error = await arm("pick", {"cell": [0, 0], "hold": True, "resume": True})
        self.assertEqual((status, error), ("rejected", "no_resume_state"))

        await arm("pick", {"cell": [0, 0], "hold": True})
        status, _, error = await arm("pick", {"cell": [0, 1], "hold": True})
        self.assertEqual((status, error), ("rejected", "resume_required"))

    async def test_place_interruption_reports_place_resume(self):
        arm = self.handler(speed=0.1)
        await arm("pick", {"cell": [0, 0], "hold": True})
        placing = asyncio.create_task(arm("place", {}))
        await asyncio.sleep(0.01)
        placing.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await placing
        await arm("estop", {})
        status, data, error = await arm("reset", {})
        self.assertEqual((status, error, data),
                         ("done", None, {"resume": "place", "holding": True, "placed": False}))

    async def test_cancel_keeps_grip_until_second_cancel(self):
        arm = self.handler()
        await arm("pick", {"cell": [0, 0], "hold": True})
        _, first, _ = await arm("reset", {"cancel": True})
        _, second, _ = await arm("reset", {"cancel": True})
        self.assertTrue(first["holding"])
        self.assertFalse(second["holding"])


class MegaResumeGuardTest(unittest.TestCase):
    def bridge(self):
        writes = []

        async def publish(_topic, _body):
            return None

        bridge = Bridge(lambda value: writes.append(value) or True, publish)
        return bridge, writes

    def test_safe_pre_station_plan_is_replayed_after_start(self):
        bridge, writes = self.bridge()
        bridge.on_plan({"no": 1, "act": "MEASURE", "to": None})
        self.assertEqual(writes, ["yok"])
        writes.clear()
        bridge.stop_all(keep=True)
        self.assertIsNone(bridge.resume_blocker())
        self.assertTrue(bridge.on_belt_run())
        self.assertEqual(writes, ["x", "p", "yok"])

    def test_station_and_arm2_states_block_resume(self):
        bridge, _ = self.bridge()
        bridge.at_station = {"no": 1, "act": "MEASURE"}
        self.assertEqual(bridge.resume_blocker(), "measurement_active")
        bridge.at_station = None
        bridge.arm_fifo.append((1, "A_BOX"))
        self.assertEqual(bridge.resume_blocker(), "arm2_queue")


class ControllerInterlockTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.old_flag = line_controller.RESUME_ESTOP
        line_controller.RESUME_ESTOP = True

    def tearDown(self):
        line_controller.RESUME_ESTOP = self.old_flag

    def controller(self, arm_data):
        controller = LineController()
        controller.mode = "estop"
        controller.step = "estop"
        controller.resume_ctx = {"mode": "running"}
        controller.estop_source = "WPF"
        controller.estop_button = None
        controller.event = AsyncMock()
        controller.publish = AsyncMock()

        async def set_step(step, message=None):
            controller.step, controller.message = step, message

        async def send(device, action, params=None, **_kwargs):
            self.assertEqual(action, "reset")
            return arm_data if device == "arm1" else {}

        controller.set_step = set_step
        controller.send = send
        return controller

    async def test_reset_only_arms_resume_and_does_not_start_cycle(self):
        controller = self.controller({"resume": "hold", "holding": True, "placed": False})
        await controller.reset_estop()
        self.assertEqual((controller.mode, controller.step), ("paused", "resume_ready"))
        self.assertTrue(controller.resume_ready)
        self.assertTrue(controller.cycle is None or controller.cycle.done())

    async def test_invalid_v27_state_never_becomes_resume_ready(self):
        controller = self.controller({"resume": "place", "holding": False, "placed": False})
        await controller.reset_estop()
        self.assertEqual((controller.mode, controller.step), ("estop", "estop"))
        self.assertFalse(controller.resume_ready)

    async def test_arm_recovery_requires_idle_and_keeps_start_blocked_while_holding(self):
        controller = self.controller(None)
        controller.mode, controller.step = "paused", "wait_operator"
        controller.send = AsyncMock(side_effect=CmdError("rejected", "arm1 pick: resume_required"))
        controller.wait_operator = AsyncMock(side_effect=line_controller.StopRun())
        with self.assertRaises(line_controller.StopRun):
            await controller.pick([0, 0])
        self.assertTrue(controller.arm_stuck)
        controller.send = AsyncMock(side_effect=[{"holding": True}, {"holding": False}])
        await controller.on_ui({"action": "reset"})
        controller.send.assert_not_awaited()

        controller.mode = controller.step = "idle"
        await controller.on_ui({"action": "start"})
        self.assertIsNone(controller.cycle)
        controller.estop_pressed.add("estop_1")
        await controller.on_ui({"action": "reset"})
        controller.send.assert_not_awaited()
        controller.estop_pressed.clear()

        await controller.on_ui({"action": "reset"})
        self.assertTrue(controller.arm_stuck)
        self.assertIn("집게 열기 대기", controller.message)
        await controller.on_ui({"action": "start"})
        self.assertIsNone(controller.cycle)
        await controller.on_ui({"action": "reset"})
        self.assertFalse(controller.arm_stuck)
        self.assertEqual(controller.send.await_args_list, [call("arm1", "reset", {"cancel": True})] * 2)

    async def test_physical_button_release_alone_does_not_reset(self):
        controller = self.controller({"resume": "none", "holding": False, "placed": False})
        controller.estop_pressed.add("estop_1")
        controller.send = AsyncMock()
        await controller.on_estop({"device": "mega", "kind": "BUTTON_RELEASED", "button_id": "estop_1"})
        self.assertEqual(controller.mode, "estop")
        controller.send.assert_not_awaited()

    async def test_holding_without_resume_path_blocks_reset_and_resume(self):
        controller = self.controller(None)
        controller.send = AsyncMock(return_value={"resume": "none", "holding": True, "placed": False})
        await controller.reset_estop()
        self.assertEqual((controller.mode, controller.step), ("estop", "resume_blocked"))
        self.assertFalse(controller.resume_ready)
        await controller.on_ui({"action": "resume"})
        await controller.on_ui({"action": "reset"})
        controller.send.assert_awaited_once_with("arm1", "reset")
        controller.send.reset_mock()
        controller.send.side_effect = [{}, {"holding": False}]
        await controller.on_ui({"action": "stop"})
        self.assertEqual(controller.mode, "idle")
        self.assertEqual(controller.send.await_args_list, [
            call("mega", "reset", {"cancel": True}), call("arm1", "reset", {"cancel": True}),
        ])

    async def test_mega_reset_retry_preserves_placed_without_repick(self):
        controller = self.controller(None)
        controller.battery_id = 7
        controller.inflight = {"bid": 7, "cell": [0, 1], "picked_at": "original"}
        controller.send = AsyncMock(side_effect=[
            {"resume": "none", "holding": False, "placed": True},
            CmdError("failed", "mega reset failed"),
            {},
        ])
        await controller.reset_estop()
        self.assertEqual(controller.mode, "estop")
        await controller.reset_estop()
        self.assertTrue(controller.resume_ready)
        self.assertTrue(controller.resume_info["placed"])
        self.assertEqual(controller.send.await_args_list, [
            call("arm1", "reset"),
            call("mega", "reset", {"keep": True}),
            call("mega", "reset", {"keep": True}),
        ])
        controller.send.reset_mock()
        await controller.pick(controller.inflight["cell"], resume="placed")
        controller.send.assert_not_awaited()
        self.assertEqual([(p.bid, p.picked_at) for p in controller.belt], [(7, "original")])

    async def test_unsafe_mega_queue_blocks_resume_but_allows_explicit_cancel(self):
        controller = self.controller(None)
        controller.belt.append(line_controller.Puck(1, [0, 0], "original"))
        controller.send = AsyncMock(side_effect=[
            {"resume": "hold", "holding": True, "placed": False},
            CmdError("failed", "mega reset: resume_unsafe_arm2_queue"),
        ])
        await controller.reset_estop()
        self.assertEqual((controller.mode, controller.step), ("estop", "resume_blocked"))
        self.assertFalse(controller.resume_ready)
        self.assertEqual([p.bid for p in controller.belt], [1])
        controller.send.reset_mock()
        await controller.on_ui({"action": "resume"})
        await controller.on_ui({"action": "reset"})
        await controller.on_estop({"device": "mega", "kind": "BUTTON_PRESSED", "button_id": "estop_1"})
        await controller.on_ui({"action": "stop"})
        controller.send.assert_not_awaited()
        self.assertEqual(controller.step, "resume_blocked")

        await controller.on_estop({"device": "mega", "kind": "BUTTON_RELEASED", "button_id": "estop_1"})
        controller.send.side_effect = [{}, {"holding": True}]
        await controller.on_ui({"action": "stop"})
        self.assertEqual(controller.send.await_args_list, [
            call("mega", "reset", {"cancel": True}), call("arm1", "reset", {"cancel": True}),
        ])
        self.assertEqual(controller.mode, "idle")
        self.assertTrue(controller.arm_stuck)


if __name__ == "__main__":
    unittest.main()
