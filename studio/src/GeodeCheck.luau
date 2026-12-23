-- 由 animgen geode --studio 在 Edit 中内联。模型不挂入 Workspace，无模拟键盘输入。
local origin = CFrame.new(4, 2, 5) * CFrame.Angles(0, .6, 0)
local sample = Geode.build(spec, elements, origin)
local function snapshot(demo)
	local result = {}
	for _, p in ipairs(demo.model:GetDescendants()) do
		if p:IsA("BasePart") then
			result[p:GetFullName()] = {cf=p.CFrame, size=p.Size}
		elseif p:IsA("Attachment") then
			result[p:GetFullName()] = {cf=p.WorldCFrame}
		end
	end
	return result
end
local initial = snapshot(sample)
local count = #sample.model:GetDescendants()
local function check(demo, skipOrbit)
	for path, item in pairs(snapshot(demo)) do
		if skipOrbit and string.find(path, ".orbit.", 1, true) then continue end
		local prev = assert(initial[path], path)
		assert(prev.cf:FuzzyEq(item.cf, .0001) and prev.size == item.size, path)
	end
end
local recolor = table.clone(spec)
recolor.element = if spec.element == "fire" then "ice" else "fire"
local second = Geode.build(recolor, elements, origin)
check(second, false)
assert(second.core.gem.Color ~= sample.core.gem.Color)
second.model:Destroy()
local revised = Geode.build(revision, elements, origin)
check(revised, true)
assert(#revised.orbit:GetChildren() == revision.orbit.count)
revised.model:Destroy()

for k = 1, 20 do
	assert(sample:begin() and not sample:begin())
	sample:advance(.25)
	assert(sample.phase == "touch")
	sample:advance(.20)
	assert(sample.phase == "opening")
	sample:advance(.51)
	assert(sample.phase == "reveal" and sample.reveals == k)
	sample:advance(.55)
	assert(sample.reveal.WorldPosition.Y > origin.Y + 3.8)
	sample:advance(1.52)
	assert(sample.phase == "idle" and sample.prompt.Enabled and sample.reveals == k)
	assert(#sample.model:GetDescendants() == count)
	check(sample, false)
end
for _, t in ipairs({.12, 1.3}) do
	assert(sample:begin())
	sample:advance(t)
	sample:reset()
	sample:advance(3.5)
	assert(sample.reveals == (if t < .25 then 20 else 21))
	check(sample, false)
end
sample.model:Destroy()
return game:GetService("HttpService"):JSONEncode({
	mode="edit", complete=20, canceled=2, reveals=sample.reveals,
	instances=count, recolor=true, counts={spec.orbit.count, revision.orbit.count}
})
