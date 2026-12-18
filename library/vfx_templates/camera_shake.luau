--!strict
-- 模板：镜头震动。只在本地玩家自己的客户端生效（LocalScript 里调用）；服务器和编辑模式预览里只记一条日志。
-- params: amplitude (stud，默认 0.3), duration (秒，默认 0.25), frequency (Hz，默认 25)
local RunService = game:GetService("RunService")
local Players = game:GetService("Players")
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local player = Players.LocalPlayer
	if not RunService:IsClient() or not player or player.Character ~= ctx.character then
		return nil
	end
	local cam = workspace.CurrentCamera
	local amp, dur, freq = p.amplitude or 0.3, p.duration or 0.25, p.frequency or 25
	local t0 = os.clock()
	local conn
	conn = RunService.RenderStepped:Connect(function()
		local t = os.clock() - t0
		if t > dur then
			conn:Disconnect()
			return
		end
		local a = amp * (1 - t / dur)
		cam.CFrame = cam.CFrame * CFrame.new(math.noise(t * freq, 0) * a, math.noise(0, t * freq) * a, 0)
	end)
	return conn
end

return Template
