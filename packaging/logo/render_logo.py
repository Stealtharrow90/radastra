"""Logo de Radastra : une étoile dorée sur des racines tressées, rendu par Blender (Cycles).

Chaque racine est une âme rouge lumineuse dans une gaine de verre blanc ; l'âme se divise
avec les rejets et s'efface vers les pointes. Tout est dessiné ici, sans image ni police tierce.

Usage (testé avec Blender 5.3) :
    blender -b --factory-startup -P render_logo.py -- sortie.png
Variables d'environnement :
    VARIANT=complete (défaut) | medium | small    versions pour les tailles d'icône
    WALLPAPER=1                                     fond d'écran 3840 × 2160
"""
import bpy, json, os, math, random, sys
from pathlib import Path

OUT = Path(sys.argv[sys.argv.index("--") + 1])
rnd = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
for t in ('OPTIX', 'CUDA'):
    try:
        prefs.compute_device_type = t
        prefs.get_devices()
        for d in prefs.devices: d.use = True
        sc.cycles.device = 'GPU'
        break
    except Exception as e:
        print("device", t, e)
sc.cycles.samples = 96
sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 1024
WALLPAPER = os.environ.get("WALLPAPER") == "1"   # fond d'écran 16:9 en 4K
if WALLPAPER: sc.render.resolution_x, sc.render.resolution_y = 3840, 2160; sc.cycles.samples = 160
sc.render.film_transparent = False
sc.view_settings.view_transform = 'Standard'
sc.view_settings.look = 'AgX - Punchy' if 'AgX - Punchy' in [i.identifier for i in sc.view_settings.bl_rna.properties['look'].enum_items] else 'None'

world = bpy.data.worlds.new("w"); sc.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.003, 0.006, 0.03, 1)

cam_data = bpy.data.cameras.new("cam"); cam_data.type = 'ORTHO'; cam_data.ortho_scale = 2.0 * (16 / 9 if WALLPAPER else 1)
cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam)
cam.location = (0, 0, 10); sc.camera = cam

def P(x, y):  # coordonnées du dessin 256 px -> monde
    return ((x - 128) / 128, (128 - y) / 128)

PALETTE = {"WORLD": "[0,0,0]", "NEB_A": "[0.9,0.9,0.92]", "NEB_B": "[0.18,0.18,0.2]", "NEB_STR": "0.6",
         "DOT": "[1,0.08,0.04]", "GOLD": "[1,0.3,0.05]", "STAR": "[1,0.22,0.02]", "STAR_CORE": "[1,0.9,0.75]",
         "SHEATH_RAMP": "[[0,[1,0.95,0.9]],[1,[0.85,0.88,0.95]]]", "CORE_RAMP": "[[0,[1,0.07,0.02]],[1,[1,0.07,0.02]]]",
         "CORE_WHITE": "0", "CORE_FADE": "1"}
for _k, _v in PALETTE.items(): os.environ.setdefault(_k, _v)
# Versions simplifiées pour les petites icônes : sans décor, racines épaissies.
#   medium (32 à 64 px) : 4 brins et 6 rejets ; small (16 et 24 px) : 4 brins seuls.
_variant = {"medium": {"SIMPLIFIED": "1", "RADIUS_SCALE": "2.6", "KEEP": "[5,22,8,25,10,27]"},
        "small": {"SIMPLIFIED": "1", "RADIUS_SCALE": "3.2", "KEEP": "[]"}}.get(os.environ.get("VARIANT", "complete"), {})
for _k, _v in _variant.items(): os.environ.setdefault(_k, _v)
SIMPLIFIED = os.environ.get("SIMPLIFIED") == "1"
def env_color(k, d):
    v = os.environ.get(k)
    return tuple(json.loads(v)) + (1,) if v else d
world.node_tree.nodes['Background'].inputs[0].default_value = env_color('WORLD', (0.003, 0.006, 0.03, 1))
def emission_mat(name, color=None, strength=3.0, ramp=None, y_range=(1, -1)):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = strength
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    if ramp:
        tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.inputs['From Min'].default_value = y_range[0]; mr.inputs['From Max'].default_value = y_range[1]
        cr = nt.nodes.new('ShaderNodeValToRGB')
        els = cr.color_ramp.elements
        els[0].position, els[0].color = ramp[0]
        els[1].position, els[1].color = ramp[-1]
        for pos, col in ramp[1:-1]:
            e = els.new(pos); e.color = col
        nt.links.new(tc.outputs['Object'], sep.inputs[0])
        nt.links.new(sep.outputs['Y'], mr.inputs['Value'])
        nt.links.new(mr.outputs['Result'], cr.inputs['Fac'])
        nt.links.new(cr.outputs['Color'], em.inputs['Color'])
    else:
        em.inputs['Color'].default_value = color
    return m

# Palette de repli (inutilisée : la gaine et l'âme ont leurs propres dégradés ci-dessus).
RAMP = [(0.0, (1.0, 1.0, 1.0, 1)), (1.0, (1.0, 1.0, 1.0, 1))]

# Géométrie figée des racines : une liste de courbes, points [x, y, rayon, profondeur]
# dans un cadre de 256 unités (x vers la droite, y vers le bas). Les 4 premières sont les
# brins de la tresse, les suivantes les rejets (moitié gauche puis moitié droite, symétriques).
segs = json.load(open(Path(__file__).resolve().parent / "roots.json", encoding="utf-8"))
if SIMPLIFIED:
    KEEP = set(json.loads(os.environ.get("KEEP", "[5, 22]")))
    RADIUS_SCALE = float(os.environ.get("RADIUS_SCALE", "2.0"))
    segs = [[[p_[0], p_[1], p_[2] * RADIUS_SCALE] + p_[3:] for p_ in sg] for i_, sg in enumerate(segs) if i_ < 4 or i_ in KEEP]
# Modèle « âme + gaine » : une âme blanche UNIQUE (réseau fusionné qui se divise aux fourches),
# enveloppée d'une gaine de verre. La gaine est transparente juste au-dessus de l'âme, opaque ailleurs.
def network(name, k_r, dz_r, rmin):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = 1.0; cu.bevel_resolution = 10; cu.use_fill_caps = True
    for sgm in segs:
        sp = cu.splines.new('POLY'); sp.points.add(len(sgm) - 1)
        W3 = [(*P(pt[0], pt[1]), pt[3] if len(pt) > 3 else 0.0) for pt in sgm]
        for i, pt in enumerate(sgm):
            r = pt[2]; X, Y, z = W3[i]; rw = max(0.0012, r * 2 / 256)
            a_, b_ = W3[max(0, i - 2)], W3[min(len(W3) - 1, i + 2)]
            dxy = ((b_[0] - a_[0]) ** 2 + (b_[1] - a_[1]) ** 2) ** 0.5 + 1e-9
            sec = (1 + ((b_[2] - a_[2]) / dxy) ** 2) ** 0.5   # pente en profondeur : le dessus du tube monte
            rr = max(rmin, k_r * rw)
            if name == "core" and os.environ.get("CORE_FADE") == "1":   # l'âme s'efface vers les pointes : bouts en verre seul
                t = min(1.0, max(0.0, (rw - 0.0022) / 0.0030)); rr = k_r * rw * t * t * (3 - 2 * t) + 1e-5
            sp.points[i].co = (X, Y, z + dz_r * rw * sec, 1); sp.points[i].radius = rr
    ob = bpy.data.objects.new(name, cu); sc.collection.objects.link(ob)
    return ob
def fuse(ob, vox, smooth_iterations=4):
    for o in sc.objects: o.select_set(False)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.convert(target='MESH')
    rm = ob.modifiers.new("remesh", 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = vox; rm.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier="remesh")
    sm = ob.modifiers.new("lisse", 'SMOOTH'); sm.iterations = smooth_iterations; sm.factor = 0.5
    bpy.ops.object.modifier_apply(modifier="lisse")
    for poly in ob.data.polygons: poly.use_smooth = True
def ramp_node(nt, ramp=None):
    ramp = ramp or RAMP
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = P(0, 66)[1]; mr.inputs['From Max'].default_value = P(0, 272)[1]
    cr = nt.nodes.new('ShaderNodeValToRGB'); els = cr.color_ramp.elements
    els[0].position, els[0].color = ramp[0]; els[1].position, els[1].color = ramp[-1]
    for pos, col in ramp[1:-1]:
        e = els.new(pos); e.color = col
    nt.links.new(tc.outputs['Object'], sep.inputs[0]); nt.links.new(sep.outputs['Y'], mr.inputs['Value']); nt.links.new(mr.outputs['Result'], cr.inputs['Fac'])
    return cr
def shader_math(nt, op, *args):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op
    for i, v in enumerate(args):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]
# gaine de verre
gaine_mat = bpy.data.materials.new("sheath"); gaine_mat.use_nodes = True; nt = gaine_mat.node_tree; nt.nodes.clear()
def env_ramp(k):
    v = os.environ.get(k)
    return [(a, tuple(c) + (1,)) for a, c in json.loads(v)] if v else None
out = nt.nodes.new('ShaderNodeOutputMaterial'); em = nt.nodes.new('ShaderNodeEmission'); tr = nt.nodes.new('ShaderNodeBsdfTransparent')
mix = nt.nodes.new('ShaderNodeMixShader'); cr = ramp_node(nt, env_ramp("SHEATH_RAMP")); nt.links.new(cr.outputs['Color'], em.inputs['Color'])
lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.5
rim = shader_math(nt, 'POWER', lw.outputs['Facing'], 1.6)
nt.links.new(shader_math(nt, 'MULTIPLY_ADD', rim, 2.2, 0.45), em.inputs['Strength'])
center = shader_math(nt, 'SUBTRACT', 1.0, lw.outputs['Facing'])
window = nt.nodes.new('ShaderNodeMapRange'); window.inputs['From Min'].default_value = 0.78; window.inputs['From Max'].default_value = 0.90
window.interpolation_type = 'SMOOTHSTEP'; nt.links.new(center, window.inputs['Value'])
mix.inputs['Fac'].default_value = 0.0; nt.links.new(em.outputs[0], mix.inputs[1]); nt.links.new(tr.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], out.inputs['Surface'])
# âme blanche lumineuse
ame_mat = bpy.data.materials.new("core"); ame_mat.use_nodes = True; nt = ame_mat.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial'); em = nt.nodes.new('ShaderNodeEmission'); cr = ramp_node(nt, env_ramp("CORE_RAMP"))
mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs["Factor"].default_value = float(os.environ.get("CORE_WHITE", "0.45"))
nt.links.new(cr.outputs['Color'], mx.inputs['A']); mx.inputs['B'].default_value = (1, 1, 1, 1)
nt.links.new(mx.outputs['Result'], em.inputs['Color'])
lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.5
c2 = shader_math(nt, 'POWER', shader_math(nt, 'SUBTRACT', 1.0, lw.outputs['Facing']), 2.0)
nt.links.new(shader_math(nt, "MULTIPLY_ADD", c2, 0.0, float(os.environ.get("CORE_STRENGTH", "1.5"))), em.inputs['Strength'])
nt.links.new(em.outputs[0], out.inputs['Surface'])
sheath = network("sheath", 1.0, 0.0, 0.0012); sheath.data.materials.append(gaine_mat)
core = network("core", 0.40, 1.2, 0.0010); core.data.materials.append(ame_mat)
if os.environ.get("FUSION", "1") == "1":
    fuse(sheath, 0.0014); fuse(core, 0.0006, 3)

# --- Étoile : forme à quatre branches très émissive, plus un cœur.
def star_mesh(name, r_long, r_short, inner, z, mat, rot=0.0):
    import bmesh
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    verts = []
    for k in range(8):
        a = rot + k * math.pi / 4
        r = (r_long if k % 4 in (0, 2) and k % 2 == 0 else r_short) if k % 2 == 0 else inner
        if k % 2 == 0:
            r = r_long if k in (0, 4) else r_short
        verts.append(bm.verts.new((r * math.sin(a), r * math.cos(a), 0)))
    c = bm.verts.new((0, 0, 0))
    for k in range(8):
        bm.faces.new((c, verts[k], verts[(k + 1) % 8]))
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    sx, sy = P(128, 62); ob.location = (sx, sy, z); ob.data.materials.append(mat)
    return ob
star_mat = emission_mat("star", color=env_color("STAR", (1.0, 0.45, 0.05, 1)), strength=6)
core_mat = emission_mat("core", color=env_color("STAR_CORE", (1.0, 0.8, 0.45, 1)), strength=9)
star_mesh("star", 0.42, 0.36, 0.04, 0.5, star_mat)
star_mesh("star2", 0.27, 0.27, 0.03, 0.49, star_mat, rot=math.pi / 4)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.035, location=(*P(128, 62), 0.6))
bpy.context.object.data.materials.append(core_mat)

# --- Étoiles du fond et poussière dorée.
dot_mat = emission_mat("dot", color=env_color("DOT", (0.75, 0.82, 1.0, 1)), strength=3)
gold_mat = emission_mat("gold", color=env_color("GOLD", (1.0, 0.6, 0.15, 1)), strength=5)
def dot(x, y, r, mat):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r, location=(x, y, -0.2))
    bpy.context.object.data.materials.append(mat)
for _ in range(0 if SIMPLIFIED else (220 if WALLPAPER else 110)):
    x, y = rnd.uniform(-1.8, 1.8) if WALLPAPER else rnd.uniform(-1, 1), rnd.uniform(-0.65 if not WALLPAPER else -1, 1)
    if abs(x) < 0.18 and y < 0.5: continue
    dot(x, y, rnd.choice([0.002, 0.0025, 0.003, 0.004, 0.006]), dot_mat)
for _ in range(0 if SIMPLIFIED else 60):
    t = rnd.random()
    sx, sy = P(128, 62)
    dot(sx + rnd.gauss(0, 0.03 + 0.12 * t), sy + 0.2 + t * 0.45, rnd.uniform(0.003, 0.007) * (1 - 0.5 * t), gold_mat)

# --- Nébuleuse : plan émissif au bruit, masqué en deux ailes qui montent.
neb = bpy.data.materials.new("neb"); neb.use_nodes = True
nt = neb.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial'); em = nt.nodes.new('ShaderNodeEmission')
tc = nt.nodes.new('ShaderNodeTexCoord')
noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 3.2
noise.inputs['Detail'].default_value = 12; noise.inputs['Roughness'].default_value = 0.62
noise2 = nt.nodes.new('ShaderNodeTexNoise'); noise2.inputs['Scale'].default_value = 9; noise2.inputs['Detail'].default_value = 8
nt.links.new(tc.outputs['Object'], noise.inputs['Vector']); nt.links.new(tc.outputs['Object'], noise2.inputs['Vector'])
# masque des ailes : |x| proche de 0.35 + 0.5*y  -> V qui s'ouvre vers le haut
sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep.inputs[0])
def math_node(op, a=None, b=None, va=None, vb=None):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op
    if a is not None: nt.links.new(a, n.inputs[0])
    elif va is not None: n.inputs[0].default_value = va
    if b is not None: nt.links.new(b, n.inputs[1])
    elif vb is not None: n.inputs[1].default_value = vb
    return n
ax = math_node('ABSOLUTE', sep.outputs['X'])
target = math_node('MULTIPLY_ADD', sep.outputs['Y'], None, vb=0.45); target.inputs[2].default_value = 0.42
diff = math_node('SUBTRACT', ax.outputs[0], target.outputs[0])
d2 = math_node('MULTIPLY', diff.outputs[0], diff.outputs[0])
g = math_node('MULTIPLY', d2.outputs[0], None, vb=-9.0)
mask = math_node('EXPONENT', g.outputs[0])
# atténuer en bas
ylow = nt.nodes.new('ShaderNodeMapRange'); nt.links.new(sep.outputs['Y'], ylow.inputs['Value'])
ylow.inputs['From Min'].default_value = -0.6; ylow.inputs['From Max'].default_value = 0.1
mask2 = math_node('MULTIPLY', mask.outputs[0], ylow.outputs['Result'])
den = nt.nodes.new('ShaderNodeMapRange'); nt.links.new(noise.outputs['Fac'], den.inputs['Value'])
den.inputs['From Min'].default_value = 0.47; den.inputs['From Max'].default_value = 0.72
dens = math_node('MULTIPLY', den.outputs['Result'], mask2.outputs[0])
mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
nt.links.new(noise2.outputs['Fac'], mix.inputs['Factor'])
mix.inputs['A'].default_value = env_color('NEB_A', (0.42, 0.06, 1.0, 1)); mix.inputs['B'].default_value = env_color('NEB_B', (0.05, 0.12, 0.9, 1))
nt.links.new(mix.outputs['Result'], em.inputs['Color'])
st = math_node('MULTIPLY', dens.outputs[0], None, vb=float(os.environ.get('NEB_STR', '0.75')))
nt.links.new(st.outputs[0], em.inputs['Strength'])
nt.links.new(em.outputs[0], out.inputs['Surface'])
if not SIMPLIFIED:
    bpy.ops.mesh.primitive_plane_add(size=4.0 if WALLPAPER else 2.2, location=(0, 0, -1))
    bpy.context.object.data.materials.append(neb)
# lueur bleue diffuse sous les racines
bed = emission_mat("bed", color=(0.12, 0.18, 0.8, 1), strength=0.25)

# --- Compositing : lueur (bloom).
try:
    tree = bpy.data.node_groups.new("comp", 'CompositorNodeTree')
    sc.compositing_node_group = tree
    rl = tree.nodes.new('CompositorNodeRLayers')
    gl = tree.nodes.new('CompositorNodeGlare')
    outn = tree.nodes.new('NodeGroupOutput')
    tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    for k, v in (("Type", 'Bloom'), ("Quality", 'High')):
        if k in gl.inputs:
            try: gl.inputs[k].default_value = v
            except Exception as e: print("glare", k, e)
    try: gl.glare_type = 'BLOOM'
    except Exception as e: print("glare_type", e)
    for k, v in (("Threshold", 0.3), ("Strength", 1.7), ("Size", 0.9), ("Saturation", 1.3), ("Mix", 0.0)):
        if k in gl.inputs:
            try: gl.inputs[k].default_value = v
            except Exception as e: print("glare", k, e)
    print("glare inputs:", [i.name for i in gl.inputs])
    tree.links.new(rl.outputs['Image'], gl.inputs['Image'])
    tree.links.new(gl.outputs['Image'], outn.inputs[0])
except Exception as e:
    print("COMPOSITOR ERROR", repr(e))

sc.render.filepath = str(OUT)
bpy.ops.render.render(write_still=True)
print("OK", OUT)
