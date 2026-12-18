--!strict
-- 模板：音效触发，用新的 Audio API（AudioPlayer → Wire → AudioEmitter，3D）。
-- params: asset (rbxassetid，必填；空的话跳过), volume (默认 1)
-- 需要 SoundService.DefaultListenerLocation 设为 Camera 或 Character 才听得到 3D 声音。
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	if not p.asset or p.asset == "" then
		return nil
	end
	local player = Instance.new("AudioPlayer")
	player.Name = "AnimgenFx_sound"
	player.Asset = p.asset
	player.Volume = p.volume or 1
	player.Parent = ctx.part
	local emitter = Instance.new("AudioEmitter")
	emitter.Parent = ctx.part
	local wire = Instance.new("Wire")
	wire.SourceInstance = player
	wire.TargetInstance = emitter
	wire.Parent = player
	player:Play()
	player.Ended:Once(function()
		player:Destroy()
		emitter:Destroy()
	end)
	return player
end

return Template
