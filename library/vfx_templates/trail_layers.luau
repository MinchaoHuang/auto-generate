--!strict
-- 模板：平滑拖尾。挂在会挥动的部件上（手、脚、武器），记录它走过的点，用一串首尾相接的 Beam 曲线连成一条光带：
--   以前用 Trail：每帧只加一段直带子，手快时一个大弯只有三四段，看着像方块拼的（2026-12-22）。
--   Beam 是贝塞尔曲线，切线在接头处连续，弯再急也是圆的；整条带子共用一张贴图，按弧长切开贴。
-- 有自己画的贴图（FxTextures 里有资产 id）时：主层 = 元素贴图，芯层 = 白色刀光；没有时退回纯色三层（芯、色带、外发光），尾巴收细。
-- params: duration（拖尾开着的时长，默认 0.4）, width（默认 0.6）, lifetime（带子留多久，默认 0.3）,
--         sparkle（沿途掉小火花，默认 true）, intensity（亮度倍数，默认 1）, art = { trail = 贴图名 }
-- 性能：最多 MAX_SEG 段 × 2–3 层 Beam，结束即删；手机上段数减半、省掉外发光。
local Template = {}

local MAX_SEG = 12
local MIN_STEP = 0.3 -- stud，走得比这还近就只挪最后一个点

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local w = p.width or 0.6
	local life = p.lifetime or 0.3
	local dur = p.duration or 0.4
	local i = K.intensity(p)
	local q = K.quality(ctx)
	local core = K.color(ctx, "core")
	local part: BasePart = ctx.part
	local root: BasePart = (ctx.character:FindFirstChild("HumanoidRootPart") or part) :: BasePart
	local maxSeg = q >= 0.5 and MAX_SEG or MAX_SEG // 2

	-- 每层：宽度、颜色、亮度、不透明度（尾 → 头）、贴图
	local look = K.look(ctx, p, "trail")
	local layers = {}
	if look.custom then
		local ww = w * 2.6 -- 贴图两边留了空，画面上的主体约占 1/3–2/3 宽
		table.insert(layers, { width = ww, color = pal.main, bright = 2 * i * K.tame(pal.main), tail = 0.9, head = 1, tex = look })
		-- 白芯只给会发光的元素；水、冰、土、风的贴图自己带亮线，再叠就糊白了
		local hot = K.look(ctx, p, "core")
		if hot.custom then
			table.insert(layers, { width = ww * 0.45, color = core, bright = 2 * i, tail = 0.3, head = 0.85, tex = hot })
		end
	else
		table.insert(layers, { width = w * 0.3, color = core, bright = 3 * i, tail = 0, head = 1, taper = true })
		table.insert(layers, { width = w, color = pal.main, bright = 2 * i, tail = 0, head = 0.7, taper = true })
		if q >= 0.5 then
			table.insert(layers, { width = w * 2, color = pal.accent, bright = 1 * i, tail = 0, head = 0.25, taper = true })
		end
	end

	local knots: { Attachment } = {}
	for k = 1, maxSeg + 1 do
		knots[k] = K.attachment(root, "ribbon" .. k)
	end
	local beams: { { Beam } } = {}
	for li, ly in layers do
		beams[li] = {}
		for k = 1, maxSeg do
			local b = Instance.new("Beam")
			b.Name = "AnimgenFx_ribbon"
			b.Attachment0, b.Attachment1 = knots[k], knots[k + 1]
			-- 不用 FaceCamera：它让每段各自朝镜头，接头处宽度方向对不上，会露出楔形的缝（2026-12-22 截图看到）。
			-- 改成每帧把接头转向镜头，相邻两段共用同一个接头，边就连上了
			b.FaceCamera = false
			b.Segments = 8
			b.LightInfluence = 0
			b.LightEmission = pal.emission or 1
			b.Brightness = ly.bright
			b.Color = ColorSequence.new(ly.color)
			b.ZOffset = -0.3 + li * 0.05 -- 放在手后面一点，手始终看得见
			b.Enabled = false
			if ly.tex then
				b.Texture = ly.tex.id
				b.TextureMode = Enum.TextureMode.Stretch
				b.TextureSpeed = 0
			end
			b.Parent = root
			beams[li][k] = b
		end
	end

	-- 沿途掉的小火花
	local pe: ParticleEmitter?
	local sparkAtt: Attachment?
	if p.sparkle ~= false then
		local att = K.attachment(part, "trailSparks")
		sparkAtt = att
		local e = Instance.new("ParticleEmitter")
		local s = K.dress(e, K.look(ctx, p, "spark"))
		e.Color = ColorSequence.new(core, pal.main)
		e.LightEmission = pal.emission or 1
		e.LightInfluence = 0
		e.Size = NumberSequence.new(0.25 * s, 0)
		e.Transparency = NumberSequence.new(0, 1)
		e.Lifetime = NumberRange.new(0.25, 0.5)
		e.Speed = NumberRange.new(0.5, 2)
		e.SpreadAngle = Vector2.new(180, 180)
		e.Acceleration = Vector3.new(0, pal.rise or 0, 0)
		e.Rate = 45 * i * (0.35 + 0.65 * q)
		e.TimeScale = ctx.timeScale or 1
		e.Parent = att
		pe = e
	end

	local now = K.clock(ctx)
	local t0 = now()
	local pts: { { pos: Vector3, t: number } } = { { pos = part.Position, t = t0 } }

	local function draw(t: number)
		while #pts > 0 and t - pts[1].t > life do
			table.remove(pts, 1)
		end
		-- 走过的点先连成平滑曲线，再按弧长等距取接头：手慢下来时点会挤在一起，直接连会出现扇形的褶子
		local fine: { Vector3 } = {}
		for k = 1, #pts - 1 do
			local p0, p1 = pts[math.max(1, k - 1)].pos, pts[k].pos
			local p2, p3 = pts[k + 1].pos, pts[math.min(#pts, k + 2)].pos
			for j = 0, 3 do
				local u = j / 4
				table.insert(fine, 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
					+ (3 * p1 - p0 - 3 * p2 + p3) * u * u * u))
			end
		end
		if #pts > 1 then
			table.insert(fine, pts[#pts].pos)
		end
		local total = 0
		local at = { 0 }
		for k = 2, #fine do
			total += (fine[k] - fine[k - 1]).Magnitude
			at[k] = total
		end
		local n = total < 0.2 and 0 or math.clamp(math.ceil(total / math.max(0.5, w * 0.8)), 1, maxSeg) + 1
		local sel: { Vector3 } = {}
		local len: { number } = {}
		local j = 1
		for k = 1, n do
			local d = total * (k - 1) / (n - 1)
			while j < #fine - 1 and at[j + 1] < d do
				j += 1
			end
			local seg = at[j + 1] - at[j]
			sel[k] = fine[j]:Lerp(fine[j + 1], seg > 1e-6 and math.clamp((d - at[j]) / seg, 0, 1) or 0)
			len[k] = d
		end
		if n < 2 or total < 0.2 then
			for _, row in beams do
				for _, b in row do
					b.Enabled = false
				end
			end
			return
		end
		local cam = workspace.CurrentCamera
		local eye = cam and cam.CFrame.Position or root.Position + Vector3.new(0, 2, -8)
		local lastSide: Vector3? = nil
		for k = 1, n do
			local a, b = sel[math.max(1, k - 1)], sel[math.min(n, k + 1)]
			local dir = b - a
			dir = dir.Magnitude > 1e-3 and dir.Unit or Vector3.xAxis
			-- X = 走向（Beam 的切线），Y = 带子的宽，Z = 朝镜头的法线（2026-12-22 实测：宽度沿 Y）
			local side = dir:Cross(eye - sel[k])
			if side.Magnitude < 1e-3 then
				side = dir:Cross(math.abs(dir.Y) > 0.95 and Vector3.zAxis or Vector3.yAxis)
			end
			side = side.Unit
			if lastSide and side:Dot(lastSide) < 0 then
				side = -side -- 路线正对镜头拐过去时不要翻面
			end
			lastSide = side
			knots[k].WorldCFrame = CFrame.fromMatrix(sel[k], dir, side, dir:Cross(side).Unit)
		end
		local grow = math.min(1, total / (w * 2.5)) -- 刚起步时很短，按长度收窄，不要一出来就是个方块
		-- 末端停下后整条一起淡掉
		local fade = math.clamp(1 - (t - pts[#pts].t) / life, 0, 1)
		for li, ly in layers do
			for k = 1, maxSeg do
				local b = beams[li][k]
				if k >= n then
					b.Enabled = false
					continue
				end
				local u0, u1 = len[k] / total, len[k + 1] / total
				local d = len[k + 1] - len[k]
				b.CurveSize0, b.CurveSize1 = d / 3, d / 3
				local w0, w1 = ly.width * grow, ly.width * grow
				if ly.taper then
					w0, w1 = w0 * u0 ^ 0.7, w1 * u1 ^ 0.7
				end
				b.Width0, b.Width1 = w0, w1
				b.Transparency = NumberSequence.new(1 - fade * (ly.tail + (ly.head - ly.tail) * u0),
					1 - fade * (ly.tail + (ly.head - ly.tail) * u1))
				if ly.tex then
					b.TextureLength = u1 - u0
					b:SetTextureOffset(u0)
				end
				b.Enabled = d > 1e-3
			end
		end
	end

	local hardStop = os.clock() + (ctx.timeScale and 40 or (dur + life) * 2 + 1) -- 兜底，时钟停了也会收掉
	task.spawn(function()
		while knots[1].Parent and os.clock() < hardStop do
			local t = now()
			if t - t0 <= dur then
				local pos = part.Position
				local last, prev = pts[#pts], pts[#pts - 1]
				if not last then
					table.insert(pts, { pos = pos, t = t })
				elseif prev and (pos - prev.pos).Magnitude < MIN_STEP then
					last.pos, last.t = pos, t
				elseif (pos - last.pos).Magnitude > 1e-3 then
					table.insert(pts, { pos = pos, t = t })
				end
			else
				if pe then
					pe.Enabled = false
				end
				if t - t0 > dur + life then
					break
				end
			end
			draw(t)
			task.wait()
		end
		for _, a in knots do
			a:Destroy()
		end
		for _, row in beams do
			for _, b in row do
				b:Destroy()
			end
		end
		if pe and sparkAtt then
			pe.Enabled = false
			task.wait(K.secs(ctx, 0.5))
			sparkAtt:Destroy()
		end
	end)
	return knots[1]
end

return Template
