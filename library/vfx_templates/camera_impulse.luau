--!strict
-- 模板：镜头冲击 = 震动 + FOV 冲击。只在看这个角色的本地玩家客户端生效（FxKit.isViewer）。
--   shake：位移 + 轻微滚转的噪声震动，强度线性衰减
--   fov：FOV 先快速变化 fov_kick 度（正数 = 拉远、“冲出去”感；负数 = 推近、“收紧”感），再缓慢回到原值
-- FOV 用 FxKit.borrow 改，叠加的多个冲击互不覆盖，最后一个结束时精确复原；动作被打断时 VfxRuntime 会复原。
-- 编辑模式预览不改 Studio 镜头（会干扰截图机位），只在 playtest / 游戏里生效。
-- params: amplitude（震动 stud，默认 0.25；0 = 不震）, duration（震动秒数，默认 0.25）, frequency（Hz，默认 22）,
--         roll（滚转度数，默认 0.8）, fov_kick（度，默认 6；0 = 不改 FOV）, fov_attack（默认 0.06）,
--         fov_release（默认 0.45）, intensity, nearby（旁观者多近也生效，stud，默认 0）
-- 可访问性：游戏里应提供“减弱镜头晃动”开关，关掉时把 intensity 传 0。
local RunService = game:GetService("RunService")
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local K = ctx.kit
	if not RunService:IsRunning() or not K.isViewer(ctx, p.nearby) then
		return nil
	end
	local cam = workspace.CurrentCamera
	local i = K.intensity(p)
	if not cam or i <= 0 then
		return nil
	end
	local key = {}
	local kick = (p.fov_kick == nil and 6 or p.fov_kick) * i
	if kick ~= 0 then
		K.holdScreen(ctx, key, K.animate(ctx, p.fov_attack or 0.06, 0, p.fov_release or 0.45, function(k)
			K.borrow(cam, "FieldOfView", key, kick * k)
		end, function()
			K.freeScreen(ctx, key)
			K.giveBack(cam, "FieldOfView", key)
		end))
	end
	local amp = (p.amplitude or 0.25) * i
	if amp <= 0 then
		return nil
	end
	local dur, freq, roll = p.duration or 0.25, p.frequency or 22, math.rad((p.roll or 0.8) * i)
	local t0 = os.clock()
	local seed = math.random() * 100
	-- 在默认镜头脚本之后加偏移（Camera 优先级 + 1）。默认镜头每帧重算 CFrame，偏移不会累积；
	-- Scriptable 镜头不重算，所以如果 CFrame 还是上一帧我们写的值，先撤掉上一帧的偏移再加新的，结束时撤干净。
	local name = "AnimgenFx_shake_" .. tostring(seed)
	local lastSet: CFrame?, lastOff = nil, CFrame.identity
	local function base(): CFrame
		if lastSet and cam.CFrame == lastSet then
			return lastSet * lastOff:Inverse()
		end
		return cam.CFrame
	end
	RunService:BindToRenderStep(name, Enum.RenderPriority.Camera.Value + 1, function()
		local t = (os.clock() - t0) * (ctx.timeScale or 1)
		local b = base()
		if t > dur then
			RunService:UnbindFromRenderStep(name)
			cam.CFrame = b
			return
		end
		local a = 1 - t / dur
		local n1, n2, n3 = math.noise(t * freq, seed), math.noise(seed, t * freq), math.noise(t * freq, seed, 7)
		lastOff = CFrame.new(n1 * amp * a, n2 * amp * a, 0) * CFrame.Angles(0, 0, n3 * roll * a)
		lastSet = b * lastOff
		cam.CFrame = lastSet :: CFrame
	end)
	return name
end

return Template
