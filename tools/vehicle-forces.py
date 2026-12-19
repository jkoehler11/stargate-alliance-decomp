#!/usr/bin/env python3
"""How the vehicles drive: the forces of every native `UpdateVehicle`, written as formulas and checked by running the code
(docs/systems/VEHICLES.md).

The formulas below (`copter`, `glider`, `stall`, `hover`, `car`) are read from the disassembly. To test them, the original
machine code runs in an emulator on an object filled with random numbers, with the engine's own functions replaced by stubs:
the rotation's axes, the body state, the line trace and the call that takes force and torque. The formula gets the same numbers.

The bodies of UT2004 3236 run the same way. Each function has the differences between the two builds as a switch (`epic`), and
the control is the other setting: a formula of one build has to fail on the other build's code.

    vehicle-forces.py --xbe DUMP/default.xbe --system DUMP/System --build DIR -o inventory --write-doc
    vehicle-forces.py --check | --check-doc

Generating needs the `unicorn` package; the checks do not. No value of a class default is read: all numbers are random.
"""
import argparse
import csv
import importlib.util
import math
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
DOC = os.path.join(ROOT, "docs", "systems", "VEHICLES.md")
MARK = ("<!-- generated:vehicle-forces -->", "<!-- /generated:vehicle-forces -->")
CASE_FIELDS = ["function", "build", "formula", "cases", "agree"]
CASES, SEED, TOLERANCE = 500, 3236, 2e-3
PI = math.pi


# -- the formulas ------------------------------------------------------------
def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def along(*terms):
    return [sum(k * axis[i] for k, axis in terms) for i in range(3)]


def flat(a):
    size = math.hypot(a[0], a[1])
    return (a[0] / size, a[1] / size, 0.0) if size ** 2 >= 1e-8 else (a[0], a[1], 0.0)


def unwind(a):
    while a > PI:
        a -= 2 * PI
    while a < -PI:
        a += 2 * PI
    return a


def clamp(x, limit):
    return max(-limit, min(limit, x))


def heading(a):
    """As the code has it: right for a level unit vector, and off when the nose points so steeply that `flat` gave up."""
    return math.copysign(math.acos(max(-1.0, min(1.0, a[0]))), a[1])


UP = (0.0, 0.0, 1.0)


def drag(v, output, damping, speed):
    """The brake fades out as the pedal goes down. Past 1 the sign turns."""
    return (1 - abs(v[output])) * v[damping] * speed


def lift(v, ahead, side, epic):
    """Thrust, strafe and rise of the flying vehicles, along the level axes."""
    push = "ThrustUnitForce" if "ThrustUnitForce" in v else "MaxThrustForce"
    strafe = "StrafeUnitForce" if "StrafeUnitForce" in v else "MaxStrafeForce"
    rise = "RiseUnitForce" if "RiseUnitForce" in v else "MaxRiseForce"
    if epic:
        up = v[rise] * v["OutputRise"] if v["OutputRise"] else -v["UpDamping"] * v["Velocity"][2]
    else:
        up = v[rise] * v["OutputRise"] - drag(v, "OutputRise", "UpDamping", v["Velocity"][2])
    return along((v[push] * v["OutputThrust"] - drag(v, "OutputThrust", "LongDamping", dot(ahead, v["Velocity"])), ahead),
                 (-v[strafe] * v["OutputStrafe"] - drag(v, "OutputStrafe", "LatDamping", dot(side, v["Velocity"])), side), (up, UP))


def spin_damping(v):
    x, y, _z = v["axes"]
    w = v["AngVel"]
    return along((-v["TurnDamping"] * w[2], UP), (-v["RollDamping"] * dot(x, w), x), (-v["PitchDamping"] * dot(y, w), y))


def turn(v, ahead, wanted):
    """The wanted heading moves towards the controller's at a limited rate; the torque follows the heading."""
    step = clamp(unwind(heading(wanted) - v["TargetHeading"]), v["MaxYawRate"] * v["dt"])
    target = unwind(v["TargetHeading"] + step)
    return target, unwind(target - heading(ahead)) / PI


def copter(v, epic=False):
    x, y, _z = v["axes"]
    ahead, side = flat(x), flat(y)
    force = lift(v, ahead, side, epic)
    target, off = turn(v, ahead, flat(v["desired"]))
    torque = along((clamp(off * v["TurnTorqueFactor"], v["TurnTorqueMax"]), UP),
                   (clamp(-off * v["RollTorqueTurnFactor"] + v["RollTorqueStrafeFactor"] * v["OutputStrafe"], v["RollTorqueMax"]), x),
                   (clamp(v["PitchTorqueFactor"] * v["OutputThrust"], v["PitchTorqueMax"]), y), (1, spin_damping(v)))
    return force + torque + [target]


def glider(v, epic=False):
    x, y, _z = v["axes"]
    ahead, side = flat(x), flat(y)
    force = lift(v, ahead, side, epic)
    target, off = turn(v, ahead, flat(v["desired"]))
    climb = math.asin(v["desired"][2])
    climb_force = v["RiseUnitForce"] * v["OutputThrust"] * (1 if climb > 0 else v["DownwardModifier"])
    force = along((1, force), (climb_force, v["desired"]))
    parts = [(clamp(off * v["TurnTorqueFactor"], v["TurnTorqueMax"]), UP), (1, spin_damping(v)),
             (clamp(-climb / PI * v["PitchTorqueFactor"], v["PitchTorqueMax"]), y)]
    if v["HeightAboveGround"] > 2 * v["PreferredMinHeight"]:
        parts.append((clamp(-off * v["RollTorqueTurnFactor"] + v["RollTorqueStrafeFactor"] * v["OutputStrafe"], v["RollTorqueMax"]), x))
    return force + along(*parts) + [target]


def stall(v, epic=False):
    """The turn-around: three seconds straight into a loop, then a fall until the nose points the right way."""
    x, y, z = v["axes"]
    push = v["ThrustUnitForce"] * v["OutputThrust"] - drag(v, "OutputThrust", "LongDamping", dot(x, v["Velocity"]))
    damping = (-2 * v["TurnDamping"] * dot(z, v["AngVel"]), z)
    target = v["TargetHeading"]
    if v["since"] <= 3:
        return along((push, x)) + along((-1.5 * v["PitchTorqueMax"], y), damping) + [target]
    ahead, wanted = flat(x), flat(v["desired"])
    facing = dot(ahead, wanted)
    force = along((push, x)) if facing > 0.707 else [0.0, 0.0, -50 * v["VehicleMass"]]
    target = unwind(heading(wanted))
    size = 2 * (1 - facing) * v["TurnTorqueFactor"]
    size = clamp(size if unwind(target - heading(ahead)) >= 0 else -size, 2 * v["TurnTorqueMax"])
    return force + along((size, z), (1.5 * v["PitchTorqueMax"] if facing > -0.5 else 0.0, y), damping) + [target]


def hover(v, epic=False):
    x, y, z = v["axes"]
    speed, slide, w = dot(x, v["Velocity"]), dot(y, v["Velocity"]), v["AngVel"]
    steer = v["OutputTurn"]
    push = v["MaxThrust"] * v["OutputThrust"] - v["ForwardDampFactor"] * speed
    if epic:
        push -= v["TurnDampFactor"] * abs(steer) * speed
        strafe = 0.0
        if v["OutputThrust"] < v["InvertSteeringThrottleThreshold"]:
            steer = -steer
    else:
        strafe = -v["MaxStrafeThrust"] * v["OutputStrafe"]
    return along((push, x), (strafe - v["LateralDampFactor"] * slide, y)) + along(
        (v["PitchTorqueFactor"] * v["OutputThrust"] - v["PitchDampFactor"] * dot(y, w), y),
        (-v["MaxSteerTorque"] * steer - v["SteerDampFactor"] * dot(z, w), z),
        (v["BankTorqueFactor"] * steer - v["BankDampFactor"] * dot(x, w), x)) + ([0.0] if epic else legs(v, speed))


MPH = 3600 * 7.1022727752279025e-06


def legs(v, speed):
    """The reach of the front and the rear repulsor. The middle stretch runs backwards: it begins at the far end and jumps at both."""
    front, rear, middle = v["reach"]
    own, top = (v["PreferredFrontHoverCheckDist"], v["PreferredRearHoverCheckDist"]), v["TorqueBalanceSpeed"]
    if speed <= 0:
        return [front, rear]
    if speed * MPH > top:
        return [middle, middle]
    if speed * MPH < 0.85 * top:
        return list(own)
    part = (top - speed * MPH) / top / 0.15
    return [a + (middle - a) * part for a in own]


def curve(points, x):
    """Straight lines between the points; outside their range the engine answers 0."""
    if x < points[0][0]:
        return 0.0
    for (a, b), (c, d) in zip(points, points[1:]):
        if x <= c:
            return b + (d - b) * (x - a) / (c - a)
    return 0.0


def car(v, epic=False):
    dt, count = v["dt"], v["NumPoweredWheels"]
    limit = curve(v["MaxSteerAngleCurve"], math.hypot(*v["Velocity"])) if epic else v["MaxSteerAngle"]
    steer = v["ActualSteering"] + clamp(-limit * v["Steering"] - v["ActualSteering"], v["SteerSpeed"] * dt)
    rpm, gas, brake = v["EngineRPM"], v["OutputGas"], v["OutputBrake"]
    engine = curve(v["TorqueCurve"], rpm) * gas - (1 - gas) * v["EngineBrakeFactor"] * (rpm * v["EngineBrakeRPMScale"]) ** 2
    gear = v["GearRatios"][v["Gear"]] * v["TransRatio"]
    total, spins, out = v["TotalSpinVel"], 0.0, []
    for w in v["wheels"]:
        spin = w["SpinVel"]
        share = 1 / count
        if epic and total > 0.1:
            share = (total - spin) / ((count - 1) * total)
        if not epic and abs(total) > 0.1:
            share = (abs(total) - abs(spin)) / ((count - 1) * abs(total))
        drive = engine / gear * ((1 - v["LSDFactor"]) / count + v["LSDFactor"] * share)
        grip = curve(w["LongFrictionFunc"], abs(w["SlipVel"])) * v["WheelLongFrictionScale"] * w["TireLoad"]
        grip = -grip if w["SlipVel"] < 0 else grip
        arm = v["FTScale"] * w["WheelRadius"]
        inertia = v["EngineInertia"] / abs(gear) + w["WheelInertia"]
        stop = v["MaxBrakeTorque"] * brake * (-1 if spin > 0 else 1)
        torque = clamp(stop, abs(spin) * inertia / dt) + drive
        if brake <= 0 and torque * spin >= 0 if epic else torque * spin > 0:
            force, hold = grip, 0.0
        else:
            force, hold = 0.0, v["MinBrakeFriction"] * brake + abs(grip)
        twist = 0.0 if epic and not w["bWheelOnGround"] else -torque * v["ChassisTorqueScale"]
        spin += (torque - grip * arm) / inertia * dt
        if v["Gear"] == 0 and spin > 0 or v["Gear"] > 0 and spin < 0:
            spin = 0.0
        spins += spin
        slip, side = curve(w["LatSlipFunc"], w["SlipAngle"] if epic else spin), v["WheelLatFrictionScale"] * w["TireLoad"]
        if v["OutputHandbrake"] and w["bHandbrakeWheel"]:
            slip, side = slip * w["HandbrakeSlipFactor"], side * w["HandbrakeFrictionFactor"]
        out += [force, hold, side, slip, twist, spin, {1: steer, 2: -steer}.get(w["SteerType"], 0.0)]
    result = out + [steer, spins, max(0.01, spins / gear / count * 30 / PI)]
    if epic:
        z = v["axes"][2]
        result += along((-(1 - abs(v["Steering"])) * v["TurnDamping"] * dot(z, v["AngVel"]), z))
    else:
        result += [0.0] * 3
    return result


# function: (formula, class, address or symbol)
GAME = {"StargateCopter": (copter, "StargateCopter", 0x3132B0), "DeathGlider": (glider, "DeathGlider", 0x30E440),
        "DeathGlider stall turn": (stall, "DeathGlider", 0x30D920), "StargateHover": (hover, "StargateHover", 0x314690),
        "StargateCar": (car, "StargateCar", 0x311080)}
EPIC = {"StargateCopter": (copter, "ONSChopperCraft", "AONSChopperCraft_UpdateVehicle"),
        "StargateHover": (hover, "ONSTreadCraft", "AONSTreadCraft_UpdateVehicle"),
        "StargateCar": (car, "ONSWheeledCraft", "AONSWheeledCraft_UpdateVehicle")}
WHEEL_FLOATS = ("SpinVel", "SlipVel", "SlipAngle", "TireLoad", "WheelRadius", "WheelInertia", "HandbrakeSlipFactor", "HandbrakeFrictionFactor")
SIGNED = {"OutputThrust", "OutputStrafe", "OutputRise", "OutputTurn", "Steering", "ActualSteering", "TotalSpinVel", "TargetHeading",
          "SpinVel", "SlipVel", "SlipAngle", "InvertSteeringThrottleThreshold"}


# -- random numbers ----------------------------------------------------------
def axes_of(rotation):
    p, y, r = (2 * PI * (a & 0xffff) / 65536 for a in rotation)
    sp, cp, sy, cy, sr, cr = math.sin(p), math.cos(p), math.sin(y), math.cos(y), math.sin(r), math.cos(r)
    return ((cp * cy, cp * sy, sp), (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
            (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp))


def random_curve(rng):
    return [(x, rng.uniform(0, 2)) for x in sorted(rng.uniform(0, 3) for _ in range(4))]


def scene(rng, floats):
    v = {n: rng.uniform(-3, 3) if n in SIGNED else rng.uniform(0.2, 3) for n in floats}
    v.update(dt=rng.uniform(0.01, 0.1), Rotation=[rng.randrange(65536) for _ in range(3)], DesiredRotation=[rng.randrange(65536) for _ in range(3)],
             Velocity=[rng.uniform(-3, 3) for _ in range(3)], AngVel=[rng.uniform(-3, 3) for _ in range(3)],
             HeightAboveGround=rng.uniform(0, 9), since=rng.uniform(0, 6), VehicleMass=rng.uniform(1, 3), NumPoweredWheels=4.0,
             OutputGas=rng.uniform(0, 1), OutputBrake=rng.choice((0.0, rng.uniform(0, 1))), LSDFactor=rng.uniform(0, 1),
             Gear=rng.randrange(5), OutputHandbrake=rng.random() < 0.5, TorqueCurve=random_curve(rng), MaxSteerAngleCurve=random_curve(rng),
             Steering=rng.uniform(-1, 1), OutputRise=rng.choice([0.0] + [rng.uniform(-1, 1)] * 9), MaxYawRate=rng.uniform(0, 30))
    v["GearRatios"] = [-rng.uniform(0.3, 2)] + [rng.uniform(0.3, 2) for _ in range(4)]
    v["wheels"] = [dict({n: rng.uniform(-3, 3) if n in SIGNED else rng.uniform(0.2, 3) for n in WHEEL_FLOATS}, LongFrictionFunc=random_curve(rng),
                        LatSlipFunc=random_curve(rng), bHandbrakeWheel=rng.random() < 0.5, bWheelOnGround=rng.random() < 0.5,
                        SteerType=rng.randrange(3)) for _ in range(4)]
    v.update(RandForceInterval=1e9, AccumulatedTime=0.0)           # Epic's random buffeting off
    v["StartStallTime"] = 10 - v["since"]                           # the clock stands at 10
    v["axes"], v["desired"] = axes_of(v["Rotation"]), axes_of(v["DesiredRotation"])[0]
    v["reach"] = [rng.uniform(0.2, 3) for _ in range(3)]
    v["TorqueBalanceSpeed"] = rng.uniform(0.5, 1.6) * max(0.01, abs(dot(v["axes"][0], v["Velocity"]))) * MPH
    return v


def close(a, b):
    size = 1 + max(abs(x) for x in a)
    return len(a) == len(b) and all(abs(x - y) <= TOLERANCE * size or abs(abs(x - y) - 2 * PI) < 0.01 and i == 6 for i, (x, y) in enumerate(zip(a, b)))


# -- the emulator ------------------------------------------------------------
REACH = 0x39C                                                       # CheckDist of a KRepulsor
ARENA, STACK, STUBS = 0x60000000, 0x70000000, 0x71000000


class Runner:
    """One function of one build. `stub(address, handler, bytes popped)` replaces a function; a float result goes through memory."""
    def __init__(self, tree, cls, entry):
        import unicorn
        from unicorn import x86_const as reg
        self.reg, self.tree, self.entry = reg, tree, entry
        self.key = tree.classes[cls.lower()]
        self.uc = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        for base, size in ((0, 0x1000), (ARENA, 0x100000), (STACK, 0x100000), (STUBS, 0x10000)):
            self.uc.mem_map(base, size)
        self.uc.mem_write(STUBS, b"\xf4" * 0x10000)
        self.handlers, self.free = {}, STUBS + 0x100
        self.uc.hook_add(unicorn.UC_HOOK_BLOCK, self.enter)
        self.float_at = STUBS + 0xF000

    def enter(self, uc, address, _size, _user):
        got = self.handlers.get(address)
        if got:
            sp = uc.reg_read(self.reg.UC_X86_REG_ESP)
            args = struct.unpack("<9I", bytes(uc.mem_read(sp + 4, 36)))
            result = got(uc.reg_read(self.reg.UC_X86_REG_ECX), args)
            if isinstance(result, float):
                uc.mem_write(self.float_at, struct.pack("<f", result))
            elif result is not None:
                uc.reg_write(self.reg.UC_X86_REG_EAX, result)

    def stub(self, handler, pops=0, at=None, real=False):
        at, self.free = (at, self.free) if at else (self.free, self.free + 0x20)
        self.uc.mem_write(at, (b"\xd9\x05" + struct.pack("<I", self.float_at) if real else b"") + b"\xc2" + struct.pack("<H", pops))
        self.handlers[at] = handler
        return at

    def words(self, at, *values):
        self.uc.mem_write(at, b"".join(struct.pack("<f" if isinstance(x, float) else "<I", x if isinstance(x, float) else x & 0xffffffff) for x in values))

    def floats(self, at, count):
        return list(struct.unpack("<%df" % count, bytes(self.uc.mem_read(at, 4 * count))))

    def find(self, name, key=None):
        return next(f for f in self.tree.chain(key or self.key)[1] if f.name == name)

    def put(self, base, name, value, key=None):
        f = self.find(name, key)
        if f.kind == "Bool":
            word = struct.unpack("<I", bytes(self.uc.mem_read(base + f.offset, 4)))[0]
            self.words(base + f.offset, word | f.mask if value else word & ~f.mask)
        elif f.kind == "Byte":
            self.uc.mem_write(base + f.offset, bytes([value]))
        else:
            self.words(base + f.offset, *(value if isinstance(value, (list, tuple)) else [value]))

    def get(self, base, name, key=None):
        return self.floats(base + self.find(name, key).offset, 1)[0]

    def basis(self, rotation):
        axes = axes_of([struct.unpack("<i", bytes(self.uc.mem_read(rotation + 4 * i, 4)))[0] for i in range(3)])
        return [0.0] * 3 + [c for a in axes for c in a]

    def curve_at(self, base, points, spot):
        self.words(spot, *[c for p in points for c in p])
        self.words(base, spot, len(points), len(points))

    def run(self, v):
        self.v, self.pushed, self.sent = v, [], []
        me = ARENA
        self.uc.mem_write(ARENA, b"\0" * 0x20000)
        self.prepare(me, v)
        known = {f.name: f for f in self.tree.chain(self.key)[1]}
        for name, value in v.items():
            f = known.get(name)
            if f is not None and name not in ("wheels",) and not name.endswith("Curve"):
                self.put(me, name, value)
        wheel = self.tree.classes["svehiclewheel"]
        if "Gear" in known:
            for i, w in enumerate(v["wheels"]):
                at = ARENA + 0x8000 + 0x400 * i
                self.words(ARENA + 0x7000 + 4 * i, at)
                for name, value in w.items():
                    if name.endswith("Func"):
                        self.curve_at(at + self.find(name, wheel).offset, value, at + (0x200 if name[1] == "o" else 0x280))
                    else:
                        self.put(at, name, value, wheel)
            self.words(me + known["Wheels"].offset, ARENA + 0x7000, 4, 4)
            for i, name in enumerate(n for n in ("TorqueCurve", "MaxSteerAngleCurve") if n in known):
                self.curve_at(me + known[name].offset, v[name], ARENA + 0x7100 + 0x80 * i)
        sp = STACK + 0xF0000
        self.words(sp, STUBS, v["dt"])
        self.uc.reg_write(self.reg.UC_X86_REG_ESP, sp)
        self.uc.reg_write(self.reg.UC_X86_REG_ECX, me)
        self.uc.reg_write(self.reg.UC_X86_REG_FPCW, 0x37F)
        self.uc.reg_write(self.reg.UC_X86_REG_FPSW, 0)
        self.uc.reg_write(self.reg.UC_X86_REG_FPTAG, 0xFFFF)
        self.uc.emu_start(self.entry, STUBS, count=200000)
        assert self.uc.reg_read(self.reg.UC_X86_REG_EIP) == STUBS, "the body did not return"
        total = [sum(p[i] for p in self.pushed) for i in range(6)]
        if "Gear" in known:
            out = []
            for i in range(4):
                at = ARENA + 0x8000 + 0x400 * i
                out += [self.get(at, n, wheel) for n in ("DriveForce", "LongFriction", "LatFriction", "LatSlip", "ChassisTorque", "SpinVel", "Steer")]
            return out + [self.get(me, n) for n in ("ActualSteering", "TotalSpinVel", "EngineRPM")] + total[3:]
        if isinstance(self, GameRunner) and "HoverSoftness" in known:
            return total + [self.floats(ARENA + 0x6400 + 0x400 * i + REACH, 1)[0] for i in (0, 1)]
        return total + [self.get(me, "TargetHeading") if "TargetHeading" in known else 0.0]

    # stand-ins for the engine
    def state(self, _this, args):
        self.words(args[0] + 0x28, *self.v["AngVel"])

    def take(self, _this, args):
        self.pushed.append(struct.unpack("<6f", struct.pack("<6I", *args[:6])))


class GameRunner(Runner):
    def __init__(self, tree, cls, entry, image):
        super().__init__(tree, cls, entry)
        low = 0x10000
        self.uc.mem_map(low, 0x800000)
        for s in image.sections:
            if s.fsize and s.va + s.fsize < low + 0x800000:
                self.uc.mem_write(s.va, image.read_va(s.va, s.fsize))
        self.stub(lambda *_: 1, 0, at=0xA0A30)                      # KIsAwake
        self.stub(self.rotate, 4, at=0x20280)                       # FCoords / FRotator
        self.stub(self.state, 4, at=0xA08D0)                        # KGetRigidBodyState
        self.stub(self.take, 24, at=0xA0A60)                        # force and torque
        self.stub(lambda *_: ARENA + 0x6000, 0, at=0x91450)         # the Karma side of KParams
        self.stub(lambda *_: None, 0, at=0x189C0)                   # the event NotifyCloseToGround
        self.level, self.mind = ARENA + 0x4000, ARENA + 0x5000
        self.none = self.stub(lambda *_: 0)
        self.trace = self.stub(self.ground, 32)
        self.yes = self.stub(lambda *_: 1)
        self.state_sent = self.stub(lambda *_: None, 8)
        self.animation = self.stub(lambda *_: None, 20)

    def rotate(self, this, args):
        self.words(this, *self.basis(args[0]))
        return this

    def ground(self, _this, args):
        self.words(args[0] + 4, 1, 0.0, 0.0, float(-self.v["HeightAboveGround"]))
        return 0

    def prepare(self, me, v):
        table = ARENA + 0x3000
        self.words(table, *[self.none] * 200)
        self.words(table + 0xE4, self.trace)
        self.words(table + 0x1D8, self.yes)
        self.words(table + 0x234, self.state_sent)
        self.words(table + 0x1B0, self.animation)
        self.words(me, table)
        self.words(self.level, table)
        self.words(self.mind, table)
        for name, at in (("Level", self.level), ("XLevel", self.level), ("Controller", self.mind)):
            self.put(me, name, at)
        self.put(me, "bFollowLookDir", True)
        info, mind = self.tree.classes["levelinfo"], self.tree.classes["controller"]
        self.put(self.level, "TimeSeconds", 10.0, info)
        self.put(self.mind, "DesiredRotation", v["DesiredRotation"], mind)
        self.put(self.mind, "Enemy", 1, mind)                       # not the move target, so no stall turn begins
        for i in range(3):                                          # the repulsors of the hover vehicles
            self.words(ARENA + 0x6200 + 4 * i, ARENA + 0x6400 + 0x400 * i)
            self.words(ARENA + 0x6400 + 0x400 * i + REACH, v["reach"][i])
        self.words(ARENA + 0x60D0, ARENA + 0x6200)
        self.uc.mem_write(0x7B9388, struct.pack("<I", 0x1234))      # the class DeathGliderBot; this controller is none


class EpicRunner(Runner):
    def __init__(self, tree, cls, symbol, dll):
        entry = next(rva for rva, s in dll.symbol.items() if ("?UpdateVehicle@%s@@" % symbol.split("_")[0]) in s)
        super().__init__(tree, cls, dll.base + entry)
        size = len(dll.mem) + 0xFFFF & ~0xFFFF
        self.uc.mem_map(dll.base, size)
        self.uc.mem_write(dll.base, bytes(dll.mem))
        self.maths = ARENA + 0x4000
        meet = {"?KIsAwake@AActor": (lambda *_: 1, 0), "?KGetRigidBodyState@AActor": (self.state, 4), "?KAddForces@AActor": (self.take, 24),
                "??KFCoords": (self.rotate, 8), "??_0FCoords": (self.rotate, 8), "?Vector@FRotator": (self.point, 4),
                "?Eval@FInterpCurve": (self.evaluate, 4, True), "?Printf@FString": (lambda _t, a: a[0], 0)}
        self.unmet = []
        for slot, name in imports(dll):
            got = next((h for k, h in meet.items() if name.startswith(k)), None)
            if name.startswith("?GMath@"):
                target = self.maths
            elif name == "_CIacos":                                 # the C library's, on the FPU stack: atan2(sqrt(1 - x*x), x)
                target, self.free = self.free, self.free + 0x20
                self.uc.mem_write(target, bytes.fromhex("d9c0d8c8d9e8dee1d9fad9c9d9f3c3"))
            elif got:
                target = self.stub(got[0], got[1], real=len(got) > 2)
            else:
                pops = 4 if name.startswith("??4FString") else 0
                target = self.stub(lambda *_: 0, pops)
            self.words(dll.base + slot, target)
        self.stub(lambda *_: 1, 0, at=dll.base + 0x19A0)            # the Karma side of KParams

    def rotate(self, _this, args):
        self.words(args[0], *self.basis(args[1]))
        return args[0]

    def point(self, this, args):
        self.words(args[0], *self.basis(this)[3:6])
        return args[0]

    def evaluate(self, this, args):
        at, count = struct.unpack("<2I", bytes(self.uc.mem_read(this, 8)))
        flat_ = self.floats(at, 2 * count)
        return float(curve(list(zip(flat_[::2], flat_[1::2])), struct.unpack("<f", struct.pack("<I", args[0]))[0]))

    def matrix(self, _this, args):
        x, y, z = self.v["axes"]
        self.words(args[0], *[c for a in (x, y, z, (0.0, 0.0, 0.0)) for c in (*a, 0.0)])
        return args[0]

    def prepare(self, me, v):
        table = ARENA + 0x3000
        self.words(table, *[self.stub_matrix()] * 200)
        self.words(me, table)
        names = {f.name for f in self.tree.chain(self.key)[1]}
        self.put(me, "KParams", 1)
        self.put(me, "bDriving", True)
        self.put(me, "Driver", 1)
        self.put(me, "bVehicleOnGround", True)
        if "DriverViewPitch" in names:
            self.put(me, "DriverViewPitch", v["DesiredRotation"][0])
            self.put(me, "DriverViewYaw", v["DesiredRotation"][1])
        if "bHeadingInitialized" in names:
            self.put(me, "bHeadingInitialized", True)
        v["desired"] = axes_of(v["DesiredRotation"][:2] + [0])[0]

    def stub_matrix(self):
        if not hasattr(self, "_matrix"):
            self._matrix = self.stub(self.matrix, 4)
        return self._matrix


def imports(dll):
    """[(address slot, symbol)] of a loaded DLL."""
    word = lambda at: struct.unpack_from("<I", dll.mem, at)[0]
    text = lambda at: bytes(dll.mem[at:dll.mem.index(b"\0", at)]).decode("latin1")
    at, out = dll.dirs[1][0], []
    while word(at + 12):
        names, slots = word(at) or word(at + 16), word(at + 16)
        i = 0
        while word(names + 4 * i):
            entry = word(names + 4 * i)
            out.append((slots + 4 * i, "#%d" % (entry & 0xffff) if entry >> 31 else text(entry + 2)))
            i += 1
        at += 20
    return out


# -- the measurement ----------------------------------------------------
def names_of(runner):
    """The float properties the vehicle's own classes declare."""
    own = {"Pawn", "Actor", "Object"}
    return sorted({f.name for f in runner.tree.chain(runner.key)[1] if f.kind == "Float" and f.owner not in own}
                  - {"Steering", "Throttle", "Rise"} | {"Steering"})


def judge(runner, formula, epic, rng):
    floats = names_of(runner)
    right = wrong = 0
    for _ in range(CASES):
        v = scene(rng, floats)
        got = runner.run(v)
        right += close(got, formula(v, epic))
        other = formula(dict({n: 1.0 for n in NEEDS}, **v), not epic)
        wrong += close(got[:6], other[:6]) if formula is hover else close(got, other)      # only the game's has the repulsors
    return right, wrong


NEEDS = ("MaxSteerAngle", "TurnDampFactor", "InvertSteeringThrottleThreshold", "MaxStrafeThrust", "OutputStrafe", "TurnDamping",
         "PreferredFrontHoverCheckDist", "PreferredRearHoverCheckDist")


def generate(args):
    def module(name, filename):
        spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    cl, lv = module("class_layout", "class-layout.py"), module("lineage", "lineage-vtable-names.py")
    image = module("xbe", "xbe.py").Xbe(args.xbe)
    tree, stock = cl.Tree(args.system), cl.Tree(args.build)
    dll = lv.Runtime(os.path.join(args.build, "Onslaught.dll"), "Onslaught")
    cases, rng = [], random.Random(SEED)
    for name, (formula, cls, entry) in GAME.items():
        runner = GameRunner(tree, cls, entry, image)
        right, wrong = judge(runner, formula, False, rng)
        cases.append(dict(function=name, build="game", formula="its own", cases=CASES, agree=right))
        if name in EPIC:
            cases.append(dict(function=name, build="game", formula="3236's", cases=CASES, agree=wrong))
    for name, (formula, cls, symbol) in EPIC.items():
        right, wrong = judge(EpicRunner(stock, cls, symbol, dll), formula, True, rng)
        cases.append(dict(function=name, build="3236 " + cls, formula="its own", cases=CASES, agree=right))
        cases.append(dict(function=name, build="3236 " + cls, formula="the game's", cases=CASES, agree=wrong))
    return cases


# -- artifacts, page, checks -------------------------------------------------
def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load(directory):
    return read_csv(os.path.join(directory, "vehicle_forces.csv"))


def report(cases):
    lines = ["| function | code | formula | same result | of |", "|---|---|---|---:|---:|"]
    lines += ["| `%s` | %s | %s | %s | %s |" % (r["function"], r["build"], r["formula"], r["agree"], r["cases"]) for r in cases]
    return "\n".join(lines)


def check(args):
    cases = load(args.out)
    bad = []
    for r in cases:
        if r["formula"] == "its own" and r["agree"] != r["cases"]:
            bad.append("%s (%s): the formula gives %s of %s" % (r["function"], r["build"], r["agree"], r["cases"]))
        if r["formula"] != "its own" and int(r["agree"]) * 4 > int(r["cases"]):
            bad.append("%s (%s): the other build's formula fits %s of %s" % (r["function"], r["build"], r["agree"], r["cases"]))
    # at rest, upright, no input: nothing pushes; the overdriven brake pushes
    v = dict.fromkeys(("MaxThrustForce", "LongDamping", "MaxStrafeForce", "LatDamping", "MaxRiseForce", "UpDamping"), 1.0)
    v.update(OutputThrust=0.0, OutputStrafe=0.0, OutputRise=0.0, Velocity=[2.0, 0.0, 0.0])
    if lift(v, (1, 0, 0), (0, 1, 0), False) != [-2.0, 0.0, 0.0]:
        bad.append("synthetic: the brake is not 2 at speed 2")
    if lift(dict(v, OutputThrust=3.0), (1, 0, 0), (0, 1, 0), False)[0] != 3 + 2 * 2:
        bad.append("synthetic: past 1 the brake does not push")
    if abs(unwind(3.5 * PI) + 0.5 * PI) > 1e-9 or curve([(0, 0), (2, 4)], 1) != 2 or curve([(0, 1), (2, 4)], 9) != 0:
        bad.append("synthetic: angle or curve")
    print("FAIL vehicle-forces: " + "; ".join(bad) if bad else "vehicle-forces: %d runs of the code, all formulas hold" %
          sum(int(r["cases"]) for r in cases if r["formula"] == "its own"))
    return 1 if bad else 0


def doc_block(path, text=None):
    page = open(path, encoding="utf-8").read()
    a, b = page.index(MARK[0]) + len(MARK[0]), page.index(MARK[1])
    if text is None:
        return page[a:b].strip("\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page[:a] + "\n" + text + "\n" + page[b:])


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--xbe")
    p.add_argument("--system")
    p.add_argument("--build", help="System directory of UT2004 3236")
    p.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    p.add_argument("--write-doc", nargs="?", const=DOC)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-doc", nargs="?", const=DOC)
    args = p.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        same = doc_block(args.check_doc) == report(load(args.out))
        print("vehicle-forces: the page matches" if same else "FAIL vehicle-forces: the page is stale; run --write-doc")
        return 0 if same else 1
    if args.xbe:
        cases = generate(args)
        write_csv(os.path.join(args.out, "vehicle_forces.csv"), CASE_FIELDS, cases)
        for r in cases:
            print(r)
    if args.write_doc:
        doc_block(args.write_doc, report(load(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
