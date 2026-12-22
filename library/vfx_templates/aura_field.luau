--!strict
-- 模板：持续光环场。在一段时间内（比如定格展示的 1 秒）让能量持续从角色身上冒出来：
--   wisps  身体周围一圈往上飘的能量丝（体积发射，跟随角色）
--   motes  绕身的小光点
--   ground 脚下一片缓慢旋转的光晕贴图
-- params: duration（默认 1.0）, rate（能量丝每秒数量，默认 30）, radius（默认 2）, parts（默认 {"wisps","motes","ground"}）, intensity
-- 性能：持续发射是最容易超预算的，画质低时 rate 自动降（FxKit.count），结束后停发并等粒子自然消失。
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local i = K.intensity(p)
	local q = K.quality(ctx)
	local ts = ctx.timeScale or 1
	local core = K.color(ctx, "core")
	local root = ctx.character:FindFirstChild("HumanoidRootPart") or ctx.part
	local r = p.radius or 2
	local made: { Instance } = {}
	local emitters: { ParticleEmitter } = {}

	local function pe(att: Attachment, props)
		local e = Instance.new("ParticleEmitter")
		e.LightInfluence = 0
		e.LightEmission = pal.emission or 1
		e.TimeScale = ts
		for k, v in props do
			(e :: any)[k] = v
		end
		e.Parent = att
		table.insert(emitters, e)
		return e
	end

	for _, kind in (p.parts or { "wisps", "motes", "ground" }) do
		if kind == "wisps" then
			local att = K.attachment(root, "auraWisps", Vector3.new(0, -1, 0))
			table.insert(made, att)
			-- 只有火苗适合当往上飘的能量丝；别的元素用柔光
			local flame = (p.art and p.art.ember) or (pal.art and pal.art.ember == "flame")
			local look = flame and K.look(ctx, p, "ember", "fire") or { id = K.textures.glow, scale = 1 }
			local k = look.custom and 1.3 * look.scale or 1
			local wisps = pe(att, {
				Color = ColorSequence.new({ ColorSequenceKeypoint.new(0, core), ColorSequenceKeypoint.new(0.4, pal.main),
					ColorSequenceKeypoint.new(1, pal.accent) }),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.6 * k), NumberSequenceKeypoint.new(0.5, 1.1 * k),
					NumberSequenceKeypoint.new(1, 0) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1), NumberSequenceKeypoint.new(0.2, 0.35),
					NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(0.6, 1.0),
				Speed = NumberRange.new(1, 2),
				Acceleration = Vector3.new(0, 6, 0),
				EmissionDirection = Enum.NormalId.Top,
				Shape = Enum.ParticleEmitterShape.Cylinder,
				ShapeStyle = Enum.ParticleEmitterShapeStyle.Surface,
				ShapeInOut = Enum.ParticleEmitterShapeInOut.Outward,
				Rotation = NumberRange.new(-20, 20),
				LockedToPart = false,
				Rate = K.count(ctx, p, p.rate or 30),
				Brightness = 1.5 * i,
			})
			K.dress(wisps, look)
			-- 圆柱发射体的大小来自所在部件；挂在 HumanoidRootPart 上大约是身体的粗细
		elseif kind == "motes" and q >= 0.5 then
			local att = K.attachment(root, "auraMotes")
			table.insert(made, att)
			pe(att, {
				Texture = K.textures.sparkle,
				Color = ColorSequence.new(core, pal.accent),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0), NumberSequenceKeypoint.new(0.3, 0.3),
					NumberSequenceKeypoint.new(1, 0) }),
				Lifetime = NumberRange.new(0.8, 1.4),
				Speed = NumberRange.new(r * 0.5, r),
				SpreadAngle = Vector2.new(180, 180),
				Drag = 2,
				Acceleration = Vector3.new(0, 1.5, 0),
				Rate = K.count(ctx, p, 18),
				Brightness = 2 * i,
			})
		elseif kind == "ground" then
			local holder = Instance.new("Part")
			holder.Name = "AnimgenFx_auraGround"
			holder.Transparency = 1
			holder.Anchored = true
			holder.CanCollide, holder.CanQuery, holder.CanTouch, holder.CastShadow = false, false, false, false
			holder.Size = Vector3.new(r * 2, 0.05, r * 2)
			holder.CFrame = CFrame.new(K.ground(ctx) + Vector3.new(0, 0.1, 0))
			holder.Parent = workspace
			table.insert(made, holder)
			local att = Instance.new("Attachment")
			att.Parent = holder
			pe(att, {
				Texture = K.textures.vortex,
				Color = ColorSequence.new(pal.main, pal.accent),
				Orientation = Enum.ParticleOrientation.VelocityPerpendicular,
				EmissionDirection = Enum.NormalId.Top,
				Speed = NumberRange.new(0.01),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, r * 1.6), NumberSequenceKeypoint.new(1, r * 2.4) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1), NumberSequenceKeypoint.new(0.3, 0.45),
					NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(0.8),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(90, 120),
				Rate = 4,
				Brightness = 2 * i,
			})
		end
	end
	K.later(ctx, p.duration or 1.0, function()
		for _, e in emitters do
			e.Enabled = false
		end
		task.wait(K.secs(ctx, 1.5))
		for _, x in made do
			x:Destroy()
		end
	end)
	return made[1]
end

return Template
