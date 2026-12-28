minetest.after(0.4, function()
  local player = {is_player=function() return true end, get_pos=function() return {x=0,y=0,z=0} end, get_look_horizontal=function() return 0 end}
  for _, callback in ipairs(minetest.registered_on_dignodes) do
    local info = debug.getinfo(callback,"S")
    if info.source:find("hapticbridge") then callback({x=2,y=0,z=0},{name="air"},player) end
  end
  minetest.request_shutdown("done",false,0)
end)
