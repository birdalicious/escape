extends RefCounted
## Converts a test world and draws its paper map: --noworld=1 --dir=folder with samplemap.pbo --to=folder for the map
func run(h: Node) -> void:
	var dir: String = h.a.dir; var out: String = h.a.to; var p := Pbo.open(dir + "/samplemap.pbo"); var c := Rap.parse(p.read("config.bin")); var o := Wrp.new(); o.read(p.read("samplemap.wrp")); var m := ArmaMap.new()
	print("convert: '", m.convert_world(o, c.cfgworlds.samplemap, "Sample map", out), "'"); RenderingServer.render_loop_enabled = true; var t := Time.get_ticks_msec(); var mp := MapPainter.new(); h.add_child(mp); print("painted: ", await mp.paint(m, out), " in ", Time.get_ticks_msec() - t, " ms")
