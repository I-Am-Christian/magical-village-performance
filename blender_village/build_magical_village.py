"""Build the Floating Isle in Blender 5.3.1. Units are metres, north is +Y."""
from pathlib import Path
from math import cos, sin, pi, tau, radians, sqrt
from random import Random

import bpy
from mathutils import Vector as V

ROOT = Path(__file__).resolve().parent
SEA = -14
rng = Random(817)
rand = rng.uniform
scene = bpy.context.scene


def configure():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global scene
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'METAL'
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == 'METAL'
            if device.use:
                scene.cycles.device = 'GPU'
    except (TypeError, RuntimeError):
        pass
    scene.cycles.samples = 64
    scene.cycles.adaptive_threshold = .01
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = 1280, 544
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.54
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 240, 24


def node(tree, kind, x, y):
    n = tree.nodes.new('ShaderNode' + kind)
    n.location = x, y
    return n


def material(name, color, rough=.65, texture=None, glow=0, leaf=False):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    tree = m.node_tree
    shader = tree.nodes.get('Principled BSDF')
    p = shader.inputs
    p['Base Color'].default_value = m.diffuse_color
    p['Roughness'].default_value = rough
    if name in ('Fired clay','Sun baked clay','Sienna','Peacock enamel') or name.startswith('Basalt'):
        p['Coat Weight'].default_value = .08 if name.startswith('Basalt') else .32
        p['Coat Roughness'].default_value = .145
    if glow:
        p['Emission Color'].default_value = m.diffuse_color
        p['Emission Strength'].default_value = glow
    if texture:
        scale, depth = texture
        noise = node(tree, 'TexNoise', -1000, 150)
        noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = 2.6
        coords = node(tree, 'TexCoord', -1250, 100)
        source = coords.outputs['Object']
        if name in ('Chestnut','Smoke darkened beams'):
            grain = node(tree,'Attribute',-1450,300)
            grain.attribute_name = 'grain'
            source = grain.outputs['Vector']
        if name in ('Furrowed oak','Chestnut','Smoke darkened beams') or name.startswith('Basalt'):
            stretch = node(tree,'VectorMath',-1160,320)
            stretch.operation = 'MULTIPLY'
            stretch.inputs[1].default_value = ((1.25,1.25,.095) if name=='Furrowed oak'
                                               else (1.8,1.8,.46) if name.startswith('Basalt') else (.043,1.76,1.76))
            tree.links.new(source,stretch.inputs[0])
            source = stretch.outputs[0]
            noise.inputs['Distortion'].default_value = .16 if name in ('Chestnut','Smoke darkened beams') else .38
        if name.startswith('Basalt') or name in ('Sandstone','Chestnut','Smoke darkened beams','Furrowed oak','Fired clay','Sienna','Sun baked clay'):
            wear = node(tree,'TexNoise',-1000,610)
            wear.inputs['Scale'].default_value = .64 if name.startswith('Basalt') else 2.2
            wear.inputs['Detail'].default_value = 2
            tree.links.new(coords.outputs['Object'],wear.inputs[0])
            sheen = node(tree,'MapRange',-650,610)
            sheen.inputs['From Min'].default_value = .29
            sheen.inputs['From Max'].default_value = .71
            sheen.inputs['To Min'].default_value = rough-.26
            sheen.inputs['To Max'].default_value = rough+.19
            tree.links.new(wear.outputs[0],sheen.inputs[0])
            tree.links.new(sheen.outputs[0],p['Roughness'])
        if name in ('Glacial lace','Jade strait'):
            if name=='Glacial lace':
                stretch = node(tree,'VectorMath',-1420,-140)
                stretch.operation = 'MULTIPLY'
                stretch.inputs[1].default_value = (1,1,0)
                # Negative flight time makes the noise descend with gravity.
                height = node(tree,'SeparateXYZ',-2210,-460)
                tree.links.new(source,height.inputs[0])
                fall = node(tree,'Math',-2010,-460)
                fall.operation = 'SUBTRACT'
                fall.inputs[0].default_value = .26
                tree.links.new(height.outputs['Z'],fall.inputs[1])
                root = node(tree,'Math',-1820,-460)
                root.operation = 'SQRT'
                tree.links.new(fall.outputs[0],root.inputs[0])
                uv = node(tree,'CombineXYZ',-1630,-460)
                tree.links.new(root.outputs[0],uv.inputs['Z'])
                stretch.operation = 'MULTIPLY_ADD'
                tree.links.new(uv.outputs[0],stretch.inputs[2])
                tree.links.new(source,stretch.inputs[0])
                source = stretch.outputs[0]
            flow = node(tree,'VectorMath',-1190,-140)
            flow.name = 'Surface flow'
            flow.operation = 'ADD'
            axis = 2 if name=='Glacial lace' else 1
            flow.inputs[1].driver_add('default_value',axis).driver.expression = '-frame*.093' if axis==2 else 'frame*.037'
            tree.links.new(source,flow.inputs[0])
            source = flow.outputs[0]
        tree.links.new(source, noise.inputs['Vector'])
        mix = node(tree, 'Mix', -680, 320)
        mix.data_type = 'RGBA'
        for i, k in ([(6,.39),(7,1.46)] if name in ('Chestnut','Sandstone','Fired clay','Sienna','Sun baked clay') else [(6,.65),(7,1.35)]):
            mix.inputs[i].default_value = (*(c*k for c in color), 1)
        relief = noise.outputs[0]
        if name in ('Furrowed oak','Chestnut','Smoke darkened beams'):
            fissures = node(tree,'ValToRGB',-835,-120)
            dark,lit = fissures.color_ramp.elements
            dark.position,lit.position = (.37,.55) if name=='Furrowed oak' else (.415,.565)
            tree.links.new(relief,fissures.inputs[0])
            relief = fissures.outputs[0]
        if name=='Backlit linen':
            weave = node(tree,'TexChecker',-840,-320)
            weave.inputs['Scale'].default_value = 21
            tree.links.new(source,weave.inputs[0])
            threads = node(tree,'Math',-650,-310)
            threads.operation = 'MULTIPLY_ADD'
            threads.inputs[1].default_value = .36
            tree.links.new(weave.outputs['Fac'],threads.inputs[0])
            tree.links.new(relief,threads.inputs[2])
            relief = threads.outputs[0]
            p['Sheen Weight'].default_value = .34
        if name=='Sandstone':
            block = node(tree,'NewGeometry',-1100,-250)
            variation = node(tree,'Math',-850,-250)
            variation.operation = 'MULTIPLY_ADD'
            variation.inputs[1].default_value = .82
            tree.links.new(block.outputs['Random Per Island'],variation.inputs[0])
            edge = node(tree,'Math',-710,-230)
            edge.operation = 'MULTIPLY_ADD'
            tree.links.new(block.outputs['Pointiness'],edge.inputs[0])
            edge.inputs[1].default_value = 2.4
            edge.inputs[2].default_value = -1.2
            tree.links.new(edge.outputs[0],variation.inputs[2])
            tree.links.new(variation.outputs[0],mix.inputs[0])
        else:
            tree.links.new(relief, mix.inputs[0])
        tree.links.new(mix.outputs[2], p['Base Color'])
        bump = node(tree, 'Bump', -630, -80)
        bump.inputs['Distance'].default_value = depth
        tree.links.new(relief, bump.inputs['Height'])
        tree.links.new(bump.outputs[0], p['Normal'])
    if name=='Glacial lace':
        # Entrained air accumulates with flight time, in moving frothy patches.
        air = node(tree,'Math',-640,-520)
        air.operation = 'MULTIPLY_ADD'
        air.inputs[1].default_value = .098
        tree.links.new(root.outputs[0],air.inputs[0])
        tree.links.new(relief,air.inputs[2])
        white = node(tree,'MapRange',-410,-520)
        white.inputs['From Min'].default_value = .66
        white.inputs['From Max'].default_value = 1.19
        tree.links.new(air.outputs[0],white.inputs[0])
        mix.inputs[7].default_value = (.83,1,.98,1)
        tree.links.new(white.outputs[0],mix.inputs[0])
        tree.links.new(mix.outputs[2],p['Emission Color'])
        transmission = node(tree,'MapRange',-180,-520)
        transmission.inputs['To Min'].default_value = .64
        transmission.inputs['To Max'].default_value = .035
        tree.links.new(white.outputs[0],transmission.inputs[0])
        tree.links.new(transmission.outputs[0],p['Transmission Weight'])
        opacity = node(tree,'MapRange',-390,-310)
        opacity.inputs['From Min'].default_value = .31
        opacity.inputs['From Max'].default_value = .55
        opacity.inputs['To Min'].default_value = .46
        tree.links.new(relief,opacity.inputs[0])
        tree.links.new(opacity.outputs[0],p['Alpha'])
    if leaf:
        trans = node(tree, 'BsdfTranslucent', 140, -280)
        trans.inputs[0].default_value = (*color, 1)
        mix = node(tree, 'MixShader', 380, 200)
        mix.inputs[0].default_value = .42
        if name.startswith('Oak leaf'):
            facing = node(tree,'LayerWeight',-210,-480)
            scatter = node(tree,'Math',120,-480)
            scatter.operation = 'MULTIPLY_ADD'
            scatter.inputs[1].default_value = .17
            scatter.inputs[2].default_value = (.16,.31,.5,.61)[int(name[-1])]
            tree.links.new(facing.outputs['Facing'],scatter.inputs[0])
            tree.links.new(scatter.outputs[0],mix.inputs[0])
        tree.links.new(shader.outputs[0], mix.inputs[1])
        tree.links.new(trans.outputs[0], mix.inputs[2])
        out = tree.nodes.get('Material Output')
        out.location.x = 610
        tree.links.new(mix.outputs[0], out.inputs[0])
    return m


def palette():
    global moss, oak, wood, trim, red, tile, gold, gilt, plaster, glass, rock, grass, leaves
    global clay_edge, clays, panes, violet, cream, teal, foam, falls, light, iron, paving, flowers
    oak = material('Furrowed oak', (.158,.072,.041), rough=.83, texture=(1.94,.115))
    wood = material('Chestnut', (.61,.32,.126), rough=.46, texture=(5,.026))
    trim = material('Smoke darkened beams', (.092,.044,.026), rough=.71, texture=(5,.034))
    red = material('Vermilion lacquer', (.76,.032,.009), .24)
    tile = material('Fired clay', (.57,.1,.032), rough=.41,texture=(12,.009))
    clay_edge = material('Scuffed terracotta',(.64,.212,.063),.86)
    gold = material('Gilt edge', (.91,.396,.057), .34, (5,.008))
    gold.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .72
    gilt = material('Sunlit eaves',(1,.51,.076),.25,glow=.46)
    gilt.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .62
    plaster = material('Honey limewash', (.98,.86,.642), texture=(4.7,.039), glow=.079)
    glass = material('Hearth windows', (1,.32,.038), .23, glow=2.55)
    panes = [glass,material('Amber panes',(1,.32,.065),.19,glow=2.29),
             material('Sky reflection',(.065,.23,.28),.11,glow=.20)]
    violet = [material('Wisteria',c,leaf=True) for c in ((.39,.12,.67),(.83,.48,.98))]
    clays = [tile,material('Sienna',(.275,.036,.013),rough=.52,texture=(11,.008)),material('Sun baked clay',(.82,.255,.081),rough=.46,texture=(14,.007))]
    light = material('Fire silk', (1,.45,.08), glow=4.2)
    rock = [material('Basalt %d'%i, c, rough=.74, texture=(1.42,.094)) for i,c in enumerate(
        [(.215,.186,.173),(.26,.218,.18),(.155,.158,.175),(.303,.255,.212)])]
    paving = material('Sandstone', (.57,.42,.28), texture=(5,.04))
    moss = material('Wet seam moss',(.047,.178,.047),.26,(5,.036))
    grass = material('Velvet meadow', (.23,.42,.045), texture=(3,.07))
    leaves = [material('Oak leaf %d'%i, c, glow=(.038,.052,.065,.085)[i], leaf=True) for i,c in enumerate(
        [(.006,.114,.068),(.032,.274,.098),(.343,.626,.057),(.96,.84,.117)])]
    cream = material('Canvas', (.99,.84,.52))
    teal = material('Peacock enamel', (.012,.29,.31), .34)
    foam = material('Sea froth', (.68,.89,.9), glow=.12)
    falls = material('Glacial lace', (.14,.61,.67), .21, (2.7,.016), .36)
    water = falls.node_tree.nodes['Principled BSDF'].inputs
    water['IOR'].default_value = 1.333
    iron = material('Deep slate', (.029,.061,.073))
    flowers = [cream, gold, red, material('Wild rose', (.98,.14,.28))]


def group(name):
    global collection
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)


def place(name, data, pos=(0,0,0)):
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    obj.location = pos
    return obj


# Batch by architectural assembly to avoid thousands of separate Blender objects.
verts, faces, slots, indices, smooth = [], [], {}, [], []


def face(ids, mat, soft=False):
    faces.append(ids)
    indices.append(slots.setdefault(mat, len(slots)))
    smooth.append(soft)


grain_coords = {}


def flush(name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for m in slots:
        mesh.materials.append(m)
    mesh.polygons.foreach_set('material_index', indices)
    mesh.polygons.foreach_set('use_smooth', smooth)
    if grain_coords:
        attr = mesh.attributes.new('grain','FLOAT_VECTOR','POINT')
        for i,co in grain_coords.items():
            attr.data[i].vector = co
        grain_coords.clear()
    mesh.update()
    for items in (verts, faces, slots, indices, smooth):
        items.clear()
    return place(name, mesh)


X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))


def radial(a):
    return X*cos(a) + Y*sin(a)


def loft(rows, mat, soft=False, caps=True):
    n = len(rows[0])
    base = len(verts)
    for row in rows:
        verts.extend(row)
    for j in range(len(rows)-1):
        for i in range(n):
            a = base+j*n+i
            b = base+j*n+(i+1)%n
            face((a,b,b+n,a+n), mat(j,i) if callable(mat) else mat, soft)
    if caps:
        face(tuple(reversed(range(base,base+n))), mat(0,0) if callable(mat) else mat)
        face(tuple(range(len(verts)-n,len(verts))), mat(len(rows)-2,0) if callable(mat) else mat)


def box(p, size, mat, u=X, v=Y, w=Z):
    a,b,c = [axis*s*.5 for s,axis in zip(size,(u,v,w))]
    if mat in (wood,trim,paving) or mat in clays:
        axes = [a,b,c]
        k = max(range(3),key=lambda i:size[i])
        length,y,z = axes[k:]+axes[:k]
        bevel = min(.089,y.length*.54,z.length*.54)
        by,bz = 1-bevel/y.length,1-bevel/z.length
        rows = []
        profile = [(-by,-1),(by,-1),(1,-bz),(1,bz),(by,1),(-by,1),(-1,bz),(-1,-bz)]
        if mat in (wood,trim):
            ry,rz = .707+.293*by,.707+.293*bz
            profile = [(-by,-1),(by,-1),(ry,-rz),(1,-bz),(1,bz),(ry,rz),
                       (by,1),(-by,1),(-ry,rz),(-1,bz),(-1,-bz),(-ry,-rz)]
        for sign in (-1,1):
            row = []
            for j,l in profile:
                grain_coords[len(verts)+len(rows)*len(profile)+len(row)] = (sign*length.length,j*y.length+V(p).x,l*z.length+V(p).z)
                chip = 0
                if mat==paving or mat in clays:
                    chip = (.082 if mat==paving else .16)*max(0,sin(13*V(p).x+7*V(p).z+len(row)*2.4+sign))**4
                row.append(V(p)+sign*length*(1-chip)+j*y*(1-chip)+l*z*(1-chip))
            rows.append(row)
        loft(rows,lambda j,i: clay_edge if mat in clays and i%2 and sin(V(p).x*17+i+V(p).y*9)>.12 else mat)
        return
    loft([[V(p)+h-a-b,V(p)+h+a-b,V(p)+h+a+b,V(p)+h-a+b] for h in (-c,c)], mat)


def tube(points, widths, mat, n=8, grain=0):
    pts = list(map(V,points))
    rows = []
    u = None
    distance = 0
    for j,p in enumerate(pts):
        d = (pts[min(j+1,len(pts)-1)]-pts[max(j-1,0)]).normalized()
        if u is None:
            u = d.orthogonal()
        v = d.cross(u).normalized()
        u = v.cross(d)
        r = widths[j] if isinstance(widths,list) else widths
        rows.append([p+(u*cos(i*tau/n)+v*sin(i*tau/n))*r*
                     (1+grain*(sin(i*2.4+j*.49)-(.93*max(0,cos(i*1.83+j*.095))**6 if mat==oak else 0))) for i in range(n)])
        if mat in (wood,trim):
            if j:
                distance += (p-pts[j-1]).length
            for i in range(n):
                grain_coords[len(verts)+j*n+i] = (distance,r*cos(i*tau/n),r*sin(i*tau/n))
    loft(rows, mat, True)


def rod(a,b,r,m,n=8):
    tube([a,b], r, m, n)


def oval(p, scale, mat, n=9, jitter=0):
    a,b,c = scale
    rows = []
    for t in (-1.49,-.86,-.31,.31,.86,1.49):
        rows.append([V(p)+V((a*cos(i*tau/n)*cos(t),b*sin(i*tau/n)*cos(t),c*sin(t)))*
                     (1+rand(-jitter,jitter)) for i in range(n)])
    loft(rows, mat, not jitter or mat in rock or mat==grass)


def loop(p,r,width,mat,u=X,v=Y):
    tube([V(p)+r*(cos(i*tau/40)*u+sin(i*tau/40)*v) for i in range(41)],width,mat)


def swell_phase(x,y):
    return .32*x+.44*y+1.27*sin(.19*x-.16*y)+.69*cos(.28*y+.13*x)


def swell(x,y):
    phase = swell_phase(x,y)
    height = (.091*sin(phase)+.106*sin(.135*x+.19*y+.36*cos(.24*x))+.048*cos(.61*x-.27*y+1.4*sin(.32*y))
              +.036*sin(.86*y-.16*x+.84*cos(.47*x-.21*y))
              +.023*cos(1.27*x+.79*y+sin(.63*y))+.016*sin(1.81*y-.94*x)
              +.022*sin(1.48*x-.58*y+.64*sin(.41*y))*(.72+.28*cos(.29*x+.36*y)))
    return SEA+height*max(0,min(1,(85-max(abs(x),abs(y)))/16))


def animate_swell(sea,spans):
    sea.shape_key_add(name='Basis')
    for i in range(2):
        wave = sea.shape_key_add(name='Rolling swell')
        for start,stop in spans:
            for point in wave.data[start:stop]:
                x,y,z = point.co
                point.co.z += (.038*cos(swell_phase(x,y)+i*pi/2)+
                               .024*sin(.73*x-.49*y-i*pi/2))*max(0,min(1,(77-max(abs(x),abs(y)))/12))
        wave.slider_min = -1
        wave.driver_add('value').driver.expression = ('sin' if i else 'cos')+'((frame-1)*.058)'


def bank(name, density, color):
    # Generated coordinates normalize each individual ellipsoid to a unit box.
    m = bpy.data.materials.new(name)
    t = m.node_tree
    t.nodes.remove(t.nodes['Principled BSDF'])
    coord = node(t,'TexCoord',-1140,0)
    radius = node(t,'VectorMath',-910,180)
    radius.operation = 'DISTANCE'
    radius.inputs[1].default_value = (.5,.5,.5)
    t.links.new(coord.outputs['Generated'],radius.inputs[0])
    fade = node(t,'MapRange',-680,180)
    fade.interpolation_type = 'SMOOTHSTEP'
    fade.inputs['From Min'].default_value = .411 if name=='Apricot cumulus' else .19
    fade.inputs['From Max'].default_value = .46
    fade.inputs['To Min'].default_value = density
    fade.inputs['To Max'].default_value = 0
    t.links.new(radius.outputs['Value'],fade.inputs[0])
    noise = node(t,'TexNoise',-910,-130)
    noise.inputs['Scale'].default_value = 5.74 if name=='Apricot cumulus' else 5
    noise.inputs['Detail'].default_value = 3.5 if name=='Apricot cumulus' else 2
    source = coord.outputs['Generated']
    if name=='Plunge spray':
        shear = node(t,'VectorMath',-1360,-240)
        shear.operation = 'MULTIPLY_ADD'
        shear.inputs[1].default_value = (-.36,0,0)
        height = node(t,'SeparateXYZ',-1580,-240)
        t.links.new(source,height.inputs[0])
        t.links.new(height.outputs['Z'],shear.inputs[0])
        t.links.new(source,shear.inputs[2])
        source = shear.outputs[0]
        flow = node(t,'VectorMath',-1120,-280)
        flow.operation = 'ADD'
        flow.inputs[1].driver_add('default_value',0).driver.expression = '-frame*.009'
        flow.inputs[1].driver_add('default_value',2).driver.expression = '-frame*.023'
        t.links.new(source,flow.inputs[0])
        source = flow.outputs[0]
    t.links.new(source,noise.inputs[0])
    mask = node(t,'MapRange',-680,-130)
    mask.inputs['From Min'].default_value = .499 if name=='Apricot cumulus' else .32
    mask.inputs['From Max'].default_value = .518 if name=='Apricot cumulus' else .63
    t.links.new(noise.outputs[0],mask.inputs[0])
    blend = node(t,'Math',-450,100)
    blend.operation = 'MULTIPLY'
    t.links.new(fade.outputs[0],blend.inputs[0])
    t.links.new(mask.outputs[0],blend.inputs[1])
    vol = node(t,'VolumeScatter',-220,100)
    vol.inputs['Color'].default_value = (*color,1)
    if name=='Plunge spray':
        vol.inputs['Anisotropy'].default_value = .54
    t.links.new(blend.outputs[0],vol.inputs['Density'])
    t.links.new(vol.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    if name=='Apricot cumulus':
        emission = node(t,'Emission',-220,-150)
        emission.inputs['Color'].default_value = (1,.88,.74,1)
        rim = node(t,'Math',-420,-280)
        rim.operation = 'MULTIPLY'
        t.links.new(blend.outputs[0],rim.inputs[0])
        # Bias the silver lining toward the upper, sun-facing lobes.
        edge = node(t,'VectorMath',-680,-430)
        edge.operation = 'DOT_PRODUCT'
        edge.inputs[1].default_value = (.21,.54,1)
        t.links.new(coord.outputs['Generated'],edge.inputs[0])
        highlight = node(t,'MapRange',-470,-540)
        highlight.inputs['From Min'].default_value = .88
        highlight.inputs['From Max'].default_value = 1.31
        t.links.new(edge.outputs['Value'],highlight.inputs[0])
        t.links.new(highlight.outputs[0],rim.inputs[1])
        gain = node(t,'Math',-240,-360)
        gain.operation = 'MULTIPLY'
        gain.inputs[1].default_value = 2.65
        t.links.new(rim.outputs[0],gain.inputs[0])
        t.links.new(gain.outputs[0],emission.inputs['Strength'])
        add = node(t,'AddShader',0,0)
        t.links.new(vol.outputs[0],add.inputs[0])
        t.links.new(emission.outputs[0],add.inputs[1])
        t.links.new(add.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    return m


def ocean():
    group('01 • Sea and atmosphere')
    water = material('Jade strait', (.011,.29,.26), .12, (1.6,.009))
    tree = water.node_tree
    p = tree.nodes['Principled BSDF'].inputs
    p['IOR'].default_value = 1.333
    p['Transmission Weight'].default_value = .29
    p['Specular IOR Level'].default_value = .17
    p['Specular Tint'].default_value = (1,.69,.32,1)
    fine = node(tree,'TexNoise',-970,-350)
    fine.noise_dimensions = '4D'
    fine.inputs['W'].driver_add('default_value').driver.expression = 'frame * 0.017'
    fine.inputs['Scale'].default_value = 19
    rough = node(tree,'MapRange',-395,520)
    rough.inputs['From Min'].default_value = .28
    rough.inputs['From Max'].default_value = .71
    rough.inputs['To Min'].default_value = .065
    rough.inputs['To Max'].default_value = .227
    tree.links.new(fine.outputs[0],rough.inputs[0])
    tree.links.new(rough.outputs[0],p['Roughness'])
    fine.inputs['Detail'].default_value = 2
    coord = tree.nodes['Texture Coordinate'].outputs['Object']
    cross = node(tree,'TexNoise',-970,-590)
    cross.inputs['Scale'].default_value = 3.8
    cross.inputs['Detail'].default_value = 2
    tint = next(n for n in tree.nodes if n.type=='MIX')
    current = tree.nodes['Surface flow'].outputs[0]
    for tex,scale in [(fine,(.086,1,.7)),(cross,(.37,1,.7))]:
        stretch = node(tree,'VectorMath',-1210,tex.location.y)
        stretch.operation = 'MULTIPLY'
        stretch.inputs[1].default_value = scale
        tree.links.new(current,stretch.inputs[0])
        tree.links.new(stretch.outputs[0],tex.inputs[0])
    chop = node(tree,'Math',-710,-420)
    chop.operation = 'MULTIPLY_ADD'
    chop.inputs[1].default_value = .53
    tree.links.new(fine.outputs[0],chop.inputs[0])
    tree.links.new(cross.outputs[0],chop.inputs[2])
    bump = node(tree,'Bump',-380,-350)
    bump.inputs['Distance'].default_value = .034
    tree.links.new(chop.outputs[0],bump.inputs['Height'])
    tree.links.new(p['Normal'].links[0].from_socket,bump.inputs['Normal'])
    tree.links.new(bump.outputs[0],p['Normal'])
    tint.inputs[6].default_value = (.018,.482,.401,1)
    tint.inputs[7].default_value = (.007,.131,.191,1)
    axis = [-800,-240,-110]+[i*.55 for i in range(-140,141)]+[110,240,800]
    n = len(axis)
    for j,y in enumerate(axis):
        for i,x in enumerate(axis):
            k = len(verts)
            verts.append((x,y,swell(x,y)))
            if i and j:
                face((k-n-1,k-n,k,k-1),water,True)
    distance = node(tree,'VectorMath',-1130,780)
    distance.operation = 'LENGTH'
    tree.links.new(coord,distance.inputs[0])
    shore = node(tree,'Math',-900,780)
    shore.operation = 'MULTIPLY_ADD'
    shoals = node(tree,'TexNoise',-1130,1030)
    shoals.inputs['Scale'].default_value = .054
    shoals.inputs['Detail'].default_value = 3
    tree.links.new(coord,shoals.inputs[0])
    shore.inputs[1].default_value = 68
    tree.links.new(shoals.outputs[0],shore.inputs[0])
    tree.links.new(distance.outputs['Value'],shore.inputs[2])
    depth = node(tree,'MapRange',-710,780)
    depth.inputs['From Min'].default_value = 51
    depth.inputs['From Max'].default_value = 92
    tree.links.new(shore.outputs[0],depth.inputs[0])
    tree.links.new(depth.outputs[0],tint.inputs[0])
    box((0,0,SEA-4),(1600,1600,.2),material('Deep channel',(.009,.183,.194)))
    sea = flush('Ripples • 1600 m')
    animate_swell(sea,[(0,n*n)])
    world = scene.world = bpy.data.worlds.new('Apricot morning')
    t = world.node_tree
    sky = node(t,'TexSky',-500,0)
    sky.sky_type = 'SINGLE_SCATTERING'
    sky.sun_elevation = radians(10)
    sky.sun_rotation = radians(14)
    sky.sun_size = radians(.59)
    sky.aerosol_density = .49
    sky.sun_intensity = .00005
    sky.location.x = -790
    horizon = node(t,'VectorMath',-480,0)
    horizon.operation = 'ADD'
    horizon.inputs[1].default_value = (.23,.47,.88)
    t.links.new(sky.outputs[0],horizon.inputs[0])
    rays = node(t,'LightPath',-720,-390)
    grade = node(t,'MixRGB',-260,-120)
    grade.blend_type = 'MULTIPLY'
    grade.inputs[2].default_value = (.366,.514,.72,1)
    t.links.new(rays.outputs['Is Camera Ray'],grade.inputs[0])
    t.links.new(horizon.outputs[0],grade.inputs[1])
    reflection = node(t,'MixRGB',-40,-180)
    reflection.blend_type = 'MULTIPLY'
    reflection.inputs[2].default_value = (.0126,.0336,.0516,1)
    t.links.new(rays.outputs['Is Glossy Ray'],reflection.inputs[0])
    t.links.new(grade.outputs[0],reflection.inputs[1])
    t.links.new(reflection.outputs[0],t.nodes['Background'].inputs[0])
    t.nodes['Background'].inputs['Strength'].default_value = .167
    cloud = bank('Apricot cumulus',.146,(1,.99,.98))
    haze = bank('Far mist',.007,(.79,.88,1))
    state = rng.getstate()
    for i in range(13):
        a = i*tau/13+.093*sin(3.4*i)
        p = radial(a)*245+Z*rand(11,26)
        summit = rand(-.95,.95)
        for j in range(3+i%3):
            offset = j-1-.5*(i%3)
            r = rand(10,16)+8*max(0,1-abs(offset-summit))
            q = p+radial(a+pi/2)*offset*12+radial(a)*rand(-9,9)+Z*(r-13+rand(-6,6))
            oval(q,(r*rand(.91,1.53),r*rand(.86,1.45),r*rand(.39,.87)*(1+.27*sin(i+offset))),cloud,12,.12)
            flush('High cumulus').visible_shadow = False
        oval(radial(a)*242-Z*10,(89,89,13+4*cos(3*i)),haze,18)
        flush('Coastal haze').visible_shadow = False
        oval(radial(a)*310-Z*5,(119,119,rand(32,52)),haze,24)
        flush('Distant haze').visible_shadow = False
    rng.setstate(state)
    # Keep the broad sources out of the strait's specular reflection.
    for name,pos,target,size,energy,color in [
            ('Morning canopy',(-23,-19,19),(-2,0,12),9,9400,(1,.77,.49)),
            ('Golden leaf edges',(19,8,25),(4,3,19),9,9780,(1,.59,.19)),
            ('Understory skylight',(-1,-5,12),(1,2,18),12,5900,(.38,.67,1)),
            ('North skylight',(-6,21,16),(0,5,9),16,4980,(.58,.79,1)),
            ('Lagoon bounce',(-7,-17,-9),(0,0,-5),15,7650,(.49,.81,1)),
            ('East sea bounce',(14,-16,-3),(7,-3,5),13,6350,(.61,.82,1)),
            ('Balcony skylight',(-8,-18,6),(-3,0,11),14,7060,(.68,.84,1)),
            ('Threshold pool',(0,-5.8,3.1),(0,-3.55,1.43),1.72,86,(1,.61,.31)),
            ('Regatta rim',(-12,-49,-10),(-11,-54,-14),8,6900,(1,.81,.49)),
            ('Skiff rim',(13,-46,-10),(13,-50,-14),5,1530,(1,.71,.34)),
            ('Sun through spray',(0,11,-11),(0,18,-13),6,3170,(1,.87,.64))]:
        area = bpy.data.lights.new(name,'AREA')
        gain = .46 if size>=9 and name!='Morning canopy' else 1
        area.energy,area.size,area.color = energy*gain,size,color
        area.shape = 'DISK'
        if name=='Threshold pool':
            area.spread = radians(74)
        area.specular_factor = 0
        lamp = place(name,area,pos)
        lamp.visible_glossy = False
        lamp.visible_transmission = False
        lamp.rotation_euler = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
    sun = bpy.data.lights.new('Honey rim','SUN')
    sun.energy, sun.angle, sun.color = 9.15, radians(.61), (1,.61,.26)
    sun.specular_factor = .32
    az,el = sky.sun_rotation,sky.sun_elevation
    direction = V((sin(az)*cos(el),cos(az)*cos(el),sin(el)))
    sunlight = place('Morning sunlight',sun)
    sunlight.visible_glossy = False
    sunlight.rotation_euler = direction.to_track_quat('Z','Y').to_euler()
    # Control the reflected solar disc separately from diffuse illumination.
    glint = sun.copy()
    glint.energy = .0216
    glint.specular_factor = .89
    glint.angle = radians(.49)
    glint.color = (1,.53,.13)
    sparkle = place('Sun on wavelets',glint)
    sparkle.rotation_euler = sunlight.rotation_euler
    sparkle.visible_diffuse = sparkle.visible_transmission = sparkle.visible_volume_scatter = False


def froth(p,r,churn=None):
    def sheet(path,width,phase,mat=foam):
        for k,b in enumerate(path):
            t = k/(len(path)-1)
            side = Z.cross(path[min(k+1,len(path)-1)]-path[max(0,k-1)]).normalized()
            for j in (-1,0,1):
                q = b+side*j*width*(.04+sin(pi*t)**2)*(1+.37*sin(1.7*k+j+phase))
                q.z = swell(q.x,q.y)+.048+width*(.19*(1-abs(j))+.12*cos(k+phase+j))
                n = len(verts)
                verts.append(q)
                if k and j>-1 and sin(k*1.32+j*.54+phase)>-.53:
                    face((n-4,n-1,n,n-3),mat,True)

    if churn is not None:
        # Keep the impact pool attached to the swell as it fans downstream.
        for j in range(13):
            a = j*2.4
            path = [p+radial(a+.31*sin(t*5+j))*r*t*(1+.21*sin(3*a+p.x))+Y*r*.37*t
                    for t in (k/18 for k in range(19))]
            sheet(path,r*.28,j,churn if j%3 else foam)
        pool = flush('Aerated impact sheets')
        animate_swell(pool,[(0,len(pool.data.vertices))])
        for ring in range(3):
            for j in range(8):
                start = j*tau/8+ring*1.27+rand(-.21,.21)
                arc = rand(.14,.48)
                path = []
                for k in range(21):
                    a = start+arc*k/20
                    b = p+radial(a)*r*(.58+.17*ring+.14*sin(3*a+p.x)+.11*cos(7*a)+.18*sin(a)+.04*sin(17*a+j))
                    b.z = swell(b.x,b.y)+.084
                    path.append(b)
                sheet(path,r*(.045-.009*ring),j+ring)
            arcs = flush('Breaking foam arcs')
            arcs.shape_key_add(name='Basis')
            expand = arcs.shape_key_add(name='Spreading wave')
            for point in expand.data:
                b = point.co
                b.xy = (p+(b-p)*(1.43+.09*sin(b.x+ring)+.06*cos(b.y))+Y*r*.54+X*r*.32*sin(p.x)).xy
                b.z = swell(b.x,b.y)-.039
            expand.driver_add('value').driver.expression = f'((frame+{ring*19})%57)/57'
        # Short eddies shedding from the boil, with open water between them.
        for j in range(16):
            a = j*2.4+rand(-.16,.16)
            center = p+radial(a)*r*rand(.38,.91)+Y*r*(.34+.47*sin(5*j))
            path = []
            for k in range(17):
                t = k/16
                path.append(center+radial(a+(-1)**j*3.8*t)*r*(.23-.16*t)+Y*r*t*.15)
            sheet(path,r*(.036+.012*sin(j)),j)
        for j in range(88):
            b = p+radial(j*2.4)*r*rand(.03,.65)+Y*rand(-.18,.63)
            s = rand(.12,.39)
            path = [b+radial(j*2.4+t)*s*2+Y*s*t for t in (-1,-.7,-.4,0,.4,.7,1)]
            sheet(path,s*.81,j,foam if j%4 else churn)
        return
    # Concentrate foam along the exposed flank.
    for j in range(26):
        a = rng.choice((3.8,4.1,5.1))+rand(-.68,.68)+.49*sin(p.x)
        q = p+radial(a)*r*rand(.74,1.08)+Y*rand(0,r*.24)
        path = []
        for i in range(6):
            b = q+(radial(a+i*.16)-radial(a))*(.96+.52*cos(j+p.y))+Y*(i*i*.015)+X*rand(-.055,.055)
            b.z = swell(b.x,b.y)+.035
            path.append(b)
        if j%4==0:
            sheet(path,min(.117,r*.075),j)
        else:
            tube(path,[.004,.021,.036,.027,.014,.003],foam if j%3 else falls,4)


def crag(p,r,h):
    n = 112
    rim = [1+.058*cos(i*tau/n*3+.8)+.043*sin(i*tau/n*7)+rand(-.032,.032) for i in range(n)]
    # Narrow faults drift across the bedding instead of following each course.
    faults = [radial(i*tau/11+.1*sin(i*3)) for i in range(11)]
    rows = []
    for z,s in [(-1,.04),(-.92,.27),(-.87,.29),(-.84,.25),(-.77,.51),(-.71,.54),(-.68,.48),(-.55,.72),(-.48,.74),(-.45,.67),(-.32,.84),(-.13,.96),(-.06,1),(0,.97)]:
        row = []
        for i in range(n):
            a = i*tau/n
            cut = .095*sin(5*a+p.x)+.056*cos(9*a)+.035*sin(2*a+z*6)
            fault = max(0,1-23*(1-max(radial(a+.21*z+.038*sin(16*z+a)).dot(d) for d in faults)))**4
            notch = .44*fault*sin(pi*min(1,-z))
            row.append(p+radial(a)*r*s*rim[i]*(1-z*cut-notch)+X*z*r*.26+Y*r*.09*sin(z*4)+
                       Z*h*z*(1+cut+.103*sin(6*a+z*2)+rand(-.037,.037)))
        rows.append(row)
    loft(rows,lambda j,i: grass if j==len(rows)-2 else rock[2 if j in (2,5,8) else (j//3+i//35)%4],False)
    # Cantilevered slabs with scalloped moss aprons, clear of the spillways.
    for i,a in enumerate((.14,.67,2.44,3.43,3.93,4.35,5.19,5.84)):
        d = radial(a)
        side = Z.cross(d)
        lip = p+d*r*(1.05+.087*sin(i*4.2))-Z*h*(.14+.095*cos(i*2.7))
        rows = []
        for k in range(13):
            t = (k-6)/6
            q = lip+r*(side*.218*t-d*(.24*t*t+.021*cos(k*3))+Z*.036*sin(4*t+i))
            rows.append([q+r*(d*x+Z*z) for x,z in
                         [(-.38,-.15),(-.04,-.078),(.015,-.027),(0,.005),(-.12,.037),(-.38,.02)]])
        loft(rows[::-1],lambda j,k: grass if k in (2,3,4) else rock[i%4],True)
        for k,row in enumerate(rows[2:-2]):
            drop = h*(.085+.32*cos(i+.47*k)**4)
            path = [row[3]+d*r*.016*sin(5*t)+side*r*.021*sin(k+6*t)*t-Z*drop*t
                    for t in (j/8 for j in range(9))]
            tube(path,[r*.033*(1-j/8.2) for j in range(9)],leaves[1+k%2],6,.23)
        tube([row[2]+d*r*.008 for row in rows],
             [r*(.014+.008*cos(k*2+i)) for k in range(13)],moss,7)
        for j in range(5):
            start = rows[3+j][2]
            length = h*(.38+.41*cos(i*3+j*.79)**4)
            curtain = [start+side*r*t*(.047*sin(t*10+i)+.026*(j-2))+
                       d*r*(.041*sin(t*5+j)*t-.21*t*t)-Z*length*t for t in (k/12 for k in range(13))]
            tube(curtain,[r*(.018+.011*(j==2))*(1-k/12.3)**1.3 for k in range(13)],oak,9,.19)
            tube([q+side*r*.043*sin(k*.41) for k,q in enumerate(curtain[4:])],
                 [r*.009*(1-k/8.2) for k in range(9)],moss,5)
        root = [rows[k][3]+d*r*.029-Z*h*.0037*(k-2)**2 for k in range(1,12)]
        tube(root,[r*.048*(1-k/10.4) for k in range(11)],oak,10,.09)
    # Broad, staggered beds overlap the dipping faults.
    for i in range(86):
        layer = i%5
        a = i*2.4
        d = radial(a)
        side = Z.cross(d)
        s = r*(.144+.032*cos(7*a)+.019*sin(i*1.73))
        z = -.22-.121*layer+.087*sin(5*a)
        center = p+d*r*(.85,.69,.61,.42,.29)[layer]+X*z*r*.19+Z*h*z
        rows = [[center+s*(d*(x*scale+.54*z)+side*y*scale*(1.54+.65*sin(i))+Z*(z*(1.09+.41*sin(i))+.46*y*cos(i)+.16*sin(i+x)))
                 for x,y in [(-1,-1),(.39,-1.32),(.96,-.62),(.83,.88),(.22,1.18),(-1,1)]]
                for z,scale in [(-.81,.67),(-.54,.96),(-.16,1),(.14,.95),(.42,.61)]]
        loft(rows,lambda j,k: rock[2 if j==0 else (layer+i//21)%4],False)
        if i%2:
            for z,mat in ((-.31,rock[2]),(-.18,rock[1]),(.12,moss)):
                seam = [center+s*(side*y+d*(1.04-.24*y*y)+Z*(z+.12*y+.05*cos(4*y+i)))
                        for y in (-1.22,-.84,-.42,0,.42,.84,1.22)]
                tube(seam,[s*w for w in (.015,.092,.115,.13,.12,.081,.02)],mat,6,.11)
        for k in range(3):
            toe = rows[2][2].lerp(rows[2][3],.17+.32*k)
            w = s*(.19+.095*sin(4*i+k))
            oval(toe,(w,w*.85,w*.69),rock[(i+k)%4],7,.12)
        if i%4==1 or layer==4:
            lip = rows[2][2].lerp(rows[2][3],.46)
            for k in range(3):
                q = lip+side*s*(k-1)*.53+Z*s*.15*sin(k+i)
                tube([q-d*s*.32-Z*s*.17,q+d*s*.17,q+d*s*.24+Z*s*.09],
                     [s*.46,s*.39,s*.28],rock[(i+k)%4],7,.17)
                if k==1:
                    tube([q,q+d*s*.31+Z*s*.17],[s*.39,s*.23],grass,8,.21)
                    for j in range(3):
                        root = [q+side*s*(.14*(j-1)+.12*sin(t*7+j))+d*s*(.51*sin(t*3)+.16)
                                -Z*s*t*(.81+.38*j+.29*sin(i)) for t in (m/7 for m in range(8))]
                        tube(root,[s*.069*(1-m/7.3) for m in range(8)],oak,6,.18)
        if layer<4 and i%3==0:
            shelf = [center+s*(side*y+d*(.96-.19*y*y)+Z*(.11+.12*y))
                     for y in (-1.6,-1.1,-.4,.3,1,1.6)]
            tube(shelf,[s*w for w in (.04,.28,.33,.29,.17,.03)],rock[layer],8)
            tube([q+Z*s*.21 for q in shelf],[s*w for w in (.02,.15,.18,.16,.08,.01)],grass,7)
        if i%3==0:
            tendril = [rows[-1][2]+side*.24*sin(k*.8+i)+d*.09*k-Z*h*(.037+.021*sin(i*4))*k for k in range(10)]
            tube(tendril,[.086-.009*k for k in range(10)],leaves[0],5)
            for k,q in enumerate(tendril[1:]):
                blade = side*(-1)**k*.41-Z*.41
                tube([q,q+blade*.55,q+blade],[.024,.15,.008],leaves[k%3],4)
        if layer<4 and i%4:
            tube([center+s*(side*y*1.51+d*(.77+.16*cos(y*3))+Z*(.23+.13*y))
                  for y in (-1,-.6,0,.65,.98)],[s*w for w in (.02,.17,.21,.12,.01)],grass,6,.22)
    for i in range(16):
        a = i*2.4
        d = radial(a)
        tangent = Z.cross(d)
        q = p+d*r*rand(.63,.86)-Z*h*.18
        length = h*rand(.38,.65)
        s = r*rand(.085,.158)
        drift = tangent*s*rand(-1,1)-d*length*.36-Z*length
        rows = [[q+drift*t+radial(a+k*tau/7)*s*w*rand(.91,1.07)
                 for k in range(7)] for t,w in [(1,.53),(.82,.78),(.59,.77),(.54,1.09),(.24,1),(0,.83)]]
        loft(rows,lambda j,k: rock[(i+j//2)%4],True)
        if i%3:
            shelf = q+drift*.23+d*s*.96
            oval(shelf,(s*.94,s*.91,s*.32),rock[1],7,.19)
            oval(shelf+Z*s*.24,(s*.83,s*.79,s*.14),grass,8,.21)
            path = [q+drift*t*.98+d*s*(1.03-.48*t)+tangent*s*.52*sin(9*t+i)
                    for t in (0,.14,.28,.41,.54,.68,.81,.96,1.11)]
            tube(path,[s*.32*(1-k/8.6) for k in range(9)],oak,8,.15)
            fork = [b+s*(tangent*sin(k*1.2)+d*cos(k*1.2))*.31-Z*.09*k
                    for k,b in enumerate(path[2:])]
            for sign in (-1,1):
                root = [path[3]+s*(tangent*sign*(.81*t+.16*sin(9*t))+d*.22*sin(5*t))-Z*h*.37*t
                        for t in (k/7 for k in range(8))]
                tube(root,[s*.083*(1-k/7.2) for k in range(8)],oak,6,.12)
            tube(fork,[s*.16*(1-k/6.3) for k in range(7)],oak,7,.12)
    for i in range(9):
        a = i*tau/9+.21+.19*sin(i*3.71+p.x)
        d = radial(a)
        path = [p+radial(a+.16*sin(7*t+i)+.19*t*(-1)**i)*r*(1.035-.68*t**1.91+.061*sin(t*8))
                -Z*h*(.055+t*(.94+.153*cos(i*4))) for t in (k/13 for k in range(14))]
        # Split vertical fins either side of the root, sinking its toe into the seam.
        for sign in (-1,1):
            rows = []
            for k in range(10,1,-1):
                side = Z.cross(d)*sign
                w = r*(.063+.029*sin(k*.81+i))
                b = path[k]+side*(w+r*.05)-d*r*.087
                rows.append([b+w*(d*x+side*y) for x,y in [(-2,-1),(1,-.8),(1.4,.28),(.54,1),(-2,1)]])
            loft(rows if sign>0 else [row[::-1] for row in rows],rock[(i+sign)%4],True)
            branch = [path[k]+side*r*(.14*t+.044*sin(9*t))+d*r*(.06-.19*t*t)
                      for k,t in enumerate((j/8 for j in range(9)),2)]
            tube(branch,[r*.058*(1-k/8.3) for k in range(9)],oak,8,.13)
            lip = rows[5][2]
            oval(lip,(r*.088,r*.071,r*.024),grass,9,.16)
            vine = [lip+side*.18*sin(k+i)+d*.13-Z*h*.053*k for k in range(8)]
            tube(vine,.034,leaves[0],5)
            for k,q in enumerate(vine):
                oval(q+side*.12*(-1)**k,(.16,.13,.23),leaves[k%3],5)
        limb(path,[r*(.122+.026*cos(i*4))*(1-k/13.3)**.91 for k in range(14)],17)
        tube([q+r*.13*(1-k/14)*(d*cos(k)+Z.cross(d)*sin(k)) for k,q in enumerate(path)],
             [r*.032*(1-k/13.4) for k in range(14)],oak,9,.09)
    for i in range(int(6*r)):
        a = i*tau/int(6*r)
        q = p+radial(a)*r*rim[int(a*n/tau)]*.95
        s = r*rand(.04,.105)
        oval(q-Z*s*1.49,(s,s,s*1.45),rng.choice(rock),7,.19)
        lip = .33+.26*sin(5*a+1)**2+.24*cos(9*a)**4
        oval(q-Z*(lip*.74),(s*1.18,s*1.12,lip),grass,7,.24)
        if i%3==1:
            d = radial(a)
            b = q-Z*h*(.19+.07*cos(7*a))
            rows = [[b+d*s*offset+Z.cross(d)*s*side+Z*s*(z+.12*side)
                     for offset,side in [(-1,-1),(.68,-1),(1.28,-.32),(.93,.87),(-1,1.42)]]
                    for z in (-.51,.12)]
            loft(rows,rock[i%4],True)
        for j in range(4):
            b = q+radial(a+rand(-.6,.6))*s*.87
            length = rand(.65,2.85)*(.54+1.36*max(0,cos(5*a+.8)))
            tube([b,b+radial(a+1.57)*.31*sin(i+j)-Z*length*.43,b-Z*length], [.12,.084,.008],rng.choice(leaves[:2]),5)
            if j==0:
                for k in range(12):
                    oval(b-Z*length*k/12+X*.12*(-1)**k,(.19,.13,.24),rng.choice(leaves[:3]),5)
        if i%7==0:
            b = q-Z*h*.39-radial(a)*r*.072
            c = b-Z*h*rand(.22,.53)-radial(a+.31)*r*.22
            tube([q-Z*.24,q+radial(a)*s-Z*s,b,c,c-Z*.38+radial(a)*(-r*.14)],[.97,.83,.54,.29,.046],oak,11,.17)
            tube([b,b+radial(a+1.7)*.9-Z*1.2,c+X*1.3],[.24,.14,.014],oak)


def islands():
    group('02 • Hanging gardens')
    churn = material('Aerated jade',(.13,.44,.42),.48,(2,.085))
    crag(V((0,0,0)),14,9.3)
    flush('Main island crag')
    crag(V((-27,-4,1)),4.6,6)
    flush('Sky-Gate crag')
    for side in (-1,1):
        for k in range(3):
            c = V((side*(8.5+k*.32),5.6,.24+k*.45))
            r = 3.45-k*.63
            rod(c-Z*.3,c+Z*.18,r,rock[1],26)
            rod(c+Z*.18,c+Z*.29,r+.04,grass,26)
    flush('Strata, rootlets and moss')
    foam_spans = []
    for i in range(34):
        # Follow short submerged ridges with smaller satellite rocks.
        if i%3==0:
            reef = radial(i*tau/34+.24*sin(i*4.71))*rand(24,58)+Z*(SEA+.04)
            q = reef.copy()
        else:
            q = reef+radial(i//3*2.4+.35*sin(i))*rand(4,8)*(1 if i%3==1 else -1)
        r = rand(1.4,3.4)*(1 if i%3==0 else .54+.21*sin(i*1.9))
        if -71<q.y<-24 and -22<q.x<24:
            q.x += 26 if q.x>=0 else -26
        aspect = .81+.32*sin(i*2.3)
        height = .62+.21*cos(i*1.71)
        oval(q-Z*.35,(r,r*aspect,r*height),rng.choice(rock),8,.15)
        if i%4:
            oval(q+Z*(r*height*.84-.32),(r*.74,r*.72*aspect,r*.15),grass,8,.11)
        start = len(verts)
        froth(q,r*1.14)
        foam_spans.append((start,len(verts)))
    animate_swell(flush('Tidal skerries'),foam_spans)
    # Continuous overlapping ridgelines, with sky light scattered into the far slopes.
    for layer,color in enumerate(((.076,.208,.202),(.17,.317,.49),(.449,.51,.68))):
        stone = material('Coastal ridge %d'%layer,color,texture=(.094,.49),glow=.07+.21*layer)
        rows = []
        for t in (0,.13,.24,.39,.52,.66,.78,.89,1):
            row = []
            for i in range(1280):
                a = tau*i/1280
                b = a+layer*1.37
                ridge = b+.048*sin((5+layer)*b)+.019*sin(11*b)+.005*cos(29*b)
                height = 7+6*layer+12*max(0,cos(7*b+1.7*sin(3*b)))**12*(.72+.28*cos(42*b))+1.6*sin(17*b+sin(43*b))+(1+.53*cos(5*b))*(6*abs(sin(4*ridge))**5+
                         3.8*cos(9*ridge+sin(5*b))**2+1.2*sin(24*ridge)+.91*cos(57*b)+.23*sin(137*b)+.11*cos(241*b))
                radius = 238+65*layer+43*t+12*sin(9*b)+4*cos(34*b+2*t)+sin(pi*t)*(5*sin(37*b+layer)+2*cos(83*b))
                row.append(radial(a)*radius+Z*(SEA-3+t*height+sin(pi*t)*(2.1*cos(32*b+3*t)+.89*sin(91*b-5*t)+.48*cos(171*b+8*t))))
            rows.append(row)
        scree = material('Ridge sunstone %d'%layer,(.46,.34,.26),texture=(.14,.58),glow=.09)
        loft(rows[::-1],lambda j,i: scree if j==0 and sin(i*.085+layer)+.42*cos(i*.405)>1.03 else stone,True,False)
    flush('Distant headlands')
    fringe = falls.copy()
    fringe.name = 'Feathered stream edges'
    edge = fringe.node_tree.nodes['Principled BSDF'].inputs
    edge['Base Color'].links[0].from_node.inputs[6].default_value = (.52,.9,.93,1)
    edge['Transmission Weight'].links[0].from_node.inputs['To Min'].default_value = .22
    alpha = edge['Alpha']
    fade = alpha.links[0].from_node
    fade.inputs['To Min'].default_value = .065
    fade.inputs['To Max'].default_value = .78
    core = material('Clear spillwater',(.056,.39,.42),.105)
    clear = core.node_tree.nodes['Principled BSDF'].inputs
    clear['IOR'].default_value = 1.333
    clear['Transmission Weight'].default_value = .87
    clear['Alpha'].default_value = .53
    mist = bank('Plunge spray',1.47,(.91,.99,1))
    cataracts = [(-5,2.84,6.7,-1.84),(5,1.23,3.8,3.24)]
    for x,width,reach,drift in cataracts:
        turbulence = .36 if x<0 else .23
        def stream(u,t):
            twist = sin(15*u+9*t+x+.72*sin(19*t+u*6))
            flow = 1+.064*sin(6*u+x)+.029*cos(17*u-x)
            return V((x+width*u*(1-.38*t+(.54 if x<0 else .17)*t*t)+drift*t*t+turbulence*t*t*twist*.44,
                      13.45+reach*t*flow+.15*sin(13*u+x)+turbulence*t*twist,
                      .16+.085*sin(11*u+x)*(1-t)-14.65*t*t))
        # Slate banks trace the feeder channels out to the spillway.
        for sign in (-1,1):
            lip = stream(sign,0)
            bank_path = [lip-Y*(3.94*t)+X*sign*(.14+.32*sin(5*t+x))+Z*(.18*t-.08)
                         for t in (j/9 for j in range(10))]
            tube(bank_path,[.31+.09*sin(j*2+x) for j in range(10)],rock[2],7,.15)
            tube([q+Z*.23 for q in bank_path],.105,moss,6)
        flush('Spillway banks')
        # Height falls as t squared. Weld the shared lip, then separate the ribbons.
        edges = (-1,-.92,-.76,-.61,-.56,-.39,-.31,-.07,.1,.17,.35,.59,.72,.91,1) if x<0 else (-1,-.8,-.55,-.42,-.13,.12,.22,.54,.83,1)
        seam = {}
        phases = []
        for i,(left,right) in enumerate(zip(edges,edges[1:])):
            start_vertex = len(verts)
            rows = []
            for j in range(-1,49):
                t = max(0,j)/48
                tear = min(1,max(0,(t*t-.30-.046*sin(i*4+x))/.29))
                tear *= .69+.31*abs(left+right)/2
                row = []
                ids = []
                for k in range(9):
                    u = left+(right-left)*k/8
                    u += tear*((left+right-2*u)*(.27+.092*sin(22*t+i)+.076*cos(4*i))+.087*sin(13*t+i*4)+.042*cos(31*t+x+i))
                    q = stream(u,t)
                    q.y += tear*((1.24 if x<0 else .61)*cos(i*4)*t+.14*sin(26*t+k*.51))
                    q.z -= .62*sin(i*2.4+x)*tear*t*(1-t)
                    if j<0:
                        q.y = 9.6
                        q.z += .21
                    row.append(q)
                    if k==0 and i and t*t<=.254:
                        ids.append(seam[j])
                    else:
                        ids.append(len(verts))
                        verts.append(q)
                    if j>=0 and k:
                        if tear>.38 and k in (1,2,7,8) and sin(42*t+i*3+k*.6)>.61:
                            continue
                        face((previous[k-1],previous[k],ids[k],ids[k-1]),fringe if tear>.1 and k in (1,8) else falls,True)
                seam[j] = ids[-1]
                previous = ids
                rows.append(row)
            # Broken streaks of entrained air, concentrated near the torn edges.
            for start in (21+i%7,30+i%6,40+i%2):
                k = 8 if (i+start)%2 else 0
                path = [row[k]+Y*.035 for row in rows[start:start+9]]
                tube(path,[.003+(.018+.007*(i%6))*sin(pi*j/8)**2 for j in range(9)],foam,5)
            for j in range(28,49,3):
                for k in (0,8):
                    q = rows[j][k]+V((.29*sin(4*j+k+i),.24*cos(j+i),.14*sin(j*7+i)))
                    r = .023+.013*cos(j*2.7+k+i)
                    oval(q,(r,r,r*(1.7+.8*sin(j))),foam,4)
            phases.extend([(i*2.4)%tau]*(len(verts)-start_vertex))
        # A folded core carries volume behind the surface even as the edges tear.
        rows = []
        for j in range(49):
            t = j/48
            rows.append([stream((.72-.48*t*t)*cos(a),t)+Y*((.24 if x<0 else .17)*(sin(a)-.68)*(1-.56*t))
                         for a in (tau*k/24 for k in range(24))])
        start_vertex = len(verts)
        loft(rows[::-1],core,True)
        phases.extend([0.]*(len(verts)-start_vertex))
        cascade = flush('Free fall')
        cascade.shape_key_add(name='Basis')
        # Quadrature keys advect a crest down the accelerating sheet in 41 frames.
        for wave,driver in ((sin,'cos'),(cos,'-sin')):
            ripple = cascade.shape_key_add(name='Descending surge '+driver)
            for point,offset in zip(ripple.data,phases):
                a,b,z = point.co
                t = sqrt(max(0,(.16-z)/14.65))
                phase = 24*t+.69*a+offset*min(1,max(0,(t*t-.254)*3))
                point.co += V((.16*wave(phase),.26*wave(phase+1.2),.11*wave(phase+.4)))*t*t
            ripple.slider_min = -1
            ripple.driver_add('value').driver.expression = f'{driver}(frame*24/41)'
        end = V((x+drift,13.45+reach,SEA))
        # Phase-shifted fountains follow parabolas from the central boil.
        state = rng.getstate()
        for j in range(19):
            for k in range(9):
                a = tau*k/9+j*.79
                r = rand(.014,.046)
                oval(radial(a)*rand(.72,1.37)+Z*rand(.77,1.31),(r,r,r*1.45),foam,4)
            jet = flush('Rebound droplets')
            jet.location = end+radial(j*2.4)*width*.72
            t = f'(((frame+{j*3})%{26+j%9})/{26+j%9})'
            for axis in (0,1):
                jet.driver_add('scale',axis).driver.expression = f'.32+1.72*{t}'
            jet.driver_add('scale',2).driver.expression = f'{8+j%8}*{t}*(1-{t})'
            jet.driver_add('location',0).driver.expression = f'{jet.location.x}+.96*{t}'
        rng.setstate(state)
        froth(end,width*1.86+2.46,churn)
        for j in range(48):
            d = radial(j*2.4)
            if j%4==0:
                # Short, flared crowns fragment into ballistic drops above the pool.
                for k in range(5):
                    t = k/4
                    for m in range(6):
                        q = end+radial(j*2.4+(m-2.5)*(.09+.06*t))*(width*.38+(1.74+.61*sin(j))*t)
                        q.z += (1.23+.49*cos(j)+.24*sin(4*m+j))*t*(2.33-1.51*t)*(.63+.18*width)
                        n = len(verts)
                        verts.append(q)
                        if m and k and (k<4 or (m+j)%3):
                            face((n-7,n-1,n,n-6),foam if k<3 else fringe,True)
            b = end+d*rand(.25,width)
            reach_out,h = rand(1.1,3.5),rand(.24,1.13)
            for k in range(4):
                t = rand(.11,.94)
                q = b+d*reach_out*t+Z*(4*h*t*(1-t))
                r = rand(.012,.049)
                oval(q,(r,r,r*1.52),foam,4)
        wash = flush('Plunge turbulence')
        animate_swell(wash,[(0,len(wash.data.vertices))])
        surge = wash.shape_key_add(name='Rebounding foam')
        for point in surge.data:
            a,b,z = point.co
            point.co += V((.18*sin(b*3),.23*cos(a*2),.26*sin(a*3+b*4)))
        surge.slider_min = -1
        surge.driver_add('value').driver.expression = f'sin(frame*.37+{x})'
        lamp = bpy.data.lights.new('Pool caustic','POINT')
        lamp.energy,lamp.color,lamp.shadow_soft_size = 154*width,(.62,.92,1),2.15
        place('Light through spindrift',lamp,end-Y*1.35+Z*1.32)
        oval(end+Y*.43+Z*.76,(1.23*width+.94,2.14,2.87),mist,14)
        plume = flush('Feathered spray')
        for sign in (-1,1):
            oval(end+X*sign*width*.87+Y*(1.3+.72*sign)+Z*.56,(3.36,1.72,1.08+.42*sign),mist,10)
            drift_cloud = flush('Drifting spindrift')
            drift_cloud.driver_add('location',0).driver.expression = f'.75+.69*sin(frame*.11+{sign+x})'
            drift_cloud.driver_add('location',1).driver.expression = f'.84+.81*sin(frame*.07+{sign+x})'
        plume.driver_add('location',2).driver.expression = f'.18*sin(frame*.19+{x})'
    # Stagger small batches along a 14.65 m free fall at 24 fps.
    for x,width,reach,drift in cataracts:
        for j in range(32):
            for k in range(7):
                r = rand(.013,.033)
                oval((rand(-width,width),rand(-.49,.49),rand(-.13,.13)),
                     (r,r,r*rand(1.6,3.4)),foam,4)
            if j%3:
                offset = X*rand(-width,width)+Y*rand(.08,.43)
                tube([offset-Z*.39,offset,offset+Z*.24],[.006,rand(.022,.049),.009],foam,5)
            drops = flush('Ballistic spray')
            period = 39+j%5
            t = f'(((frame+{j*period/32:.3f})%{period})/{period})'
            for axis in (0,1):
                drops.driver_add('scale',axis).driver.expression = f'max(0,min(1,({t}-.51)*3.5))'
            drops.driver_add('scale',2).driver.expression = f'3.68*{t}**2'
            drops.driver_add('location',0).driver.expression = f'{x}+{drift}*{t}**2+{rand(-1.16,2.34):.3f}*{t}**3'
            drops.driver_add('location',1).driver.expression = f'13.45+{reach+rand(-.48,.8):.3f}*{t}'
            drops.driver_add('location',2).driver.expression = f'.16-14.65*{t}**2'


def bridge(a,b,sag,width,paint):
    u = (b-a).normalized()
    v = Z.cross(u).normalized()
    n = int((b-a).length/.29)
    def point(t):
        return a.lerp(b,t)-Z*(4*sag*t*(1-t))
    for i in range(n):
        l,r = point(i/n),point((i+1)/n)
        axis = (r-l).normalized()
        box((l+r)/2,((r-l).length*.96,width,.12),wood,axis,v,axis.cross(v))
    for side in (-1,1):
        path = [point(i/n)+side*v*(width*.47) for i in range(n+1)]
        for h in (0,.54,1):
            tube([p+Z*h for p in path], .072 if h!=.54 else .038,paint)
        for p in path[::3]+[path[-1]]:
            rod(p-Z*.12,p+Z*1.09,.054,paint)


def deck(p,u,v,w=5,d=4):
    box(p-Z*.19,(w,d,.38),trim,u,v)
    box(p-v*d*.5-Z*.09,(w+.18,.15,.16),wood,u,v)
    for side in (-1,1):
        q = p+u*side*(w/2-.09)
        for t in range(9):
            if 5 <= t <= 7:
                continue
            b = q+v*d*(t/8-.5)
            rod(b,b+Z*.79,.044,trim)
        rod(q-v*d/2+Z*.79,q+Z*.79,.066,wood)
        for edge in (-1,1):
            b = q+v*edge*d/2
            rod(b-Z*.15,p-Z*1.9+v*edge*.5,.255,trim)
            for j in range(5):
                c = b-u*side*.38*j
                rod(c,c+Z*.79,.043,trim)
            rod(b+Z*.79,b+Z*.79-u*side*1.52,.096,wood)


def cottage(p,a,s=1):
    v,u = -radial(a),radial(a+pi/2)
    pitch_ratio = .71+.14*sin(a*4+s*3)
    ridge = 1.90+2.24*pitch_ratio
    deck(p,u,v,5*s,4.1*s)
    def at(x,y,h):
        return p+s*(u*x+v*y+Z*h)
    clay = teal if a in (.057,2.17) else iron if a==4.06 else rng.choice(clays)
    lamp = bpy.data.lights.new('Window spill','POINT')
    lamp.energy,lamp.color,lamp.shadow_soft_size = (492 if p.y>5 else 309)*s*s,(1,.41,.12),.59*s
    place('Warm balcony',lamp,at(0,-2.08,1.46))
    for i in range(7):
        box(at((i-3)*.49,0,.17),(.48*s,2.82*s,rand(.34,.56)*s),rng.choice(rock),u,v)
    for x in (-1.6,1.6):
        box(at(x,-1.52,1.93),(.41*s,.71*s,.33*s),trim,u,v)
        rod(at(x,-1.87,1.93),at(x,-1.96,1.93),.081*s,gold)
        tube([at(x,y,z) for y,z in ((-1.37,1.08),(-1.56,1.56),(-1.96,1.78),(-2.03,1.96))],
             [s*w for w in (.13,.19,.15,.08)],wood,9)
        rod(at(x,-1.48,1.37),at(x*.53,-1.48,2.03),.105*s,wood)
        oval(at(x,-1.54,1.52),(.06*s,)*3,gold)
    for x in (-.82,.82):
        box(at(x,-1.64,.49),(1.33*s,.53*s,.39*s),wood,u,v)
        box(at(x,-1.94,.61),(1.46*s,.15*s,.12*s),gold,u,v)
        box(at(x,-1.93,.33),(1.43*s,.16*s,.09*s),trim,u,v)
        for j in range(3):
            path = [at(x+.34*(j-1)+.07*sin(k+j),-2.04-.09*sin(k*.6),.7-k*(.103+.03*j))
                    for k in range(7)]
            tube(path,.027*s,leaves[0],5)
            for k,q in enumerate(path[1:]):
                oval(q+u*.066*s*(-1)**k,(.087*s,)*3,flowers[(j+1)%4] if k%3==2 else leaves[2],5)
        for i in range(10):
            q = at(x+rand(-.57,.57),-1.83,rand(.69,1.03))
            oval(q,(.155*s,)*3,leaves[1],5)
            oval(q+Z*.14*s,(.215*s,)*3,rng.choice(flowers),5)
    if rng.random()<.56:
        box(at(1.23,.74,3.04),(.46*s,.51*s,1.38*s),rock[0],u,v)
        box(at(1.23,.74,3.7),(.59*s,.61*s,.18*s),clay,u,v)
    box(at(0,0,1.05),(3.45*s,2.26*s,2.1*s),plaster,u,v)
    for side in (-1,1):
        loft([[at(x,side*y,z) for x,z in [(-1.73,2.08),(1.73,2.08),(0,ridge-.15)]]
              for y in (1.31,1.34)],plaster)
        for x in (-1.44,1.44):
            rod(at(x,side*1.39,2.04),at(0,side*1.39,ridge-.24),.084*s,trim)
        rod(at(0,side*1.4,2.04),at(0,side*1.4,ridge-.2),.091*s,wood)
        for z,height in ((.32,.64),(1.95,.3)):
            box(at(0,side*1.23,z),(3.45*s,.2*s,height*s),plaster,u,v)
        for x in (-1.67,0,1.67):
            box(at(x,side*1.34,1.05),(.29*s,.35*s,2.14*s),trim,u,v)
        for x in (-.82,.82):
            box(at(x,side*1.16,1.2),(1.12*s,.035*s,1.16*s),panes[0 if side<0 else 1],u,v)
            for dx in (-.23,.23):
                rod(at(x+dx,side*1.22,.64),at(x+dx,side*1.22,1.8),.023*s,iron)
                for h in (1.02,1.55):
                    tube([at(x+dx+.21*cos(k*pi/2),side*1.204,h+.23*sin(k*pi/2))
                          for k in range(5)],.031*s,iron,6)
            for dx in (-.61,.61):
                box(at(x+dx,side*1.32,1.2),(.24*s,.62*s,1.26*s),wood,u,v)
                box(at(x+dx*.79,side*1.27,1.2),(.083*s,.27*s,1.15*s),trim,u,v)
            box(at(x,side*1.49,.62),(1.47*s,.46*s,.17*s),wood,u,v)
            box(at(x,side*1.28,1.2),(.095*s,.32*s,1.2*s),trim,u,v)
            for h in (.59,1.36,1.81):
                box(at(x,side*1.405,h),(1.24*s,.26*s,.071*s),trim,u,v)
        for y in (-.63,.63):
            box(at(1.82*side,y,1.19),(.27*s,.14*s,1.34*s),trim,u,v)
        for z in (.63,1.81):
            box(at(1.84*side,0,z),(.36*s,1.48*s,.14*s),wood,u,v)
        box(at(1.74*side,0,1.22),(.06*s,1.12*s,1.05*s),rng.choice(panes),u,v)
        for z in (.15,1.98):
            box(at(0,0,z),(3.58*s,2.84*s,.16*s),trim,u,v)
        slope = (u-Z*pitch_ratio*side).normalized()
        normal = slope.cross(v)
        box(at(side*1.92,0,1.92),(.47*s,4.12*s,.37*s),trim,u,v)
        for k in range(8):
            x = (k+.5)*.27
            for j in range(12):
                b = at(side*x,(j-5.5+.5*(k%2)+.051*sin(j+4*k+a))*.305,ridge-x*pitch_ratio+rand(-.028,.028))
                m = clay if rng.random()<.86 else rng.choice(clays)
                weather = sin(1.31*j+.78*k+side*4+a+.85*sin(4*j+7*k))
                if clay in clays and abs(weather)>.67:
                    m = clays[1 if weather<0 else 2]
                pitch = (slope+normal*(.29+.065*weather)*side).normalized()
                box(b,(.568*s,.332*s,.18*s),m,pitch,v,pitch.cross(v))
                lip = b+pitch*side*.237*s+pitch.cross(v)*.093*s
                rod(lip-v*.146*s,lip+v*.146*s,.056*s,clay_edge if m in clays else teal,5)
                rod(b+normal*.082*s-pitch*.19*s,b+normal*.082*s+pitch*.19*s,.056*s,m,6)
            oval(at(side*x,-1.86,ridge-.13-x*pitch_ratio),(.09*s,)*3,wood,6)
        for y in (-1.84,1.84):
            tube([at(side*t,y,ridge-.17-pitch_ratio*t+.11*sin(t*3)) for t in (0,.52,1,1.51,1.96,2.24)],
                 [w*s for w in (.22,.29,.2,.31,.26,.15)],wood)
            for j in range(5):
                x = .23+.42*j
                q = at(side*x,y*1.147,ridge-.32-pitch_ratio*x+.11*sin(x*3))
                tube([q+u*side*s*.14*k-Z*s*.12*(1-k*k) for k in (-1,-.5,0,.5,1)],.064*s,clay_edge,6)
            rod(at(side*1.89,y,2.02),at(side*2.29,y,1.99),.069*s,gold)
            rod(at(0,y,ridge),at(side*2.36,y,1.9),.16*s,trim)
        oval(at(1.96*side,-1.6,1.67),(.14*s,.14*s,.24*s),glass)
    rod(at(0,-1.93,ridge+.06),at(0,1.93,ridge+.06),.19*s,clay)


def pagoda_roof(p,w,d,h,mat):
    for side in (-1,1):
        def edge(i):
            t = i/24
            return [p+X*w*t+Y*side*d+Z*h*(abs(t)**4*.43),
                    p+X*w*t*.83+Y*side*d*.49+Z*h*(.28+.18*t**4),
                    p+X*w*t*.69+Z*h*(1+.15*t**4)]
        for i in range(-24,24):
            a,b = edge(i),edge(i+1)
            for j in (0,1):
                k = len(verts)
                verts.extend([a[j],b[j],b[j+1],a[j+1]])
                ids = (k,k+1,k+2,k+3)
                face(ids if side<0 else ids[::-1],mat)
            tube([q+Z*.042 for q in a],.096,teal if i%5==0 else mat)
            for j in (0,1):
                for course in range(3):
                    t = (course+.33+.22*(i%2))/3
                    q = a[j].lerp(a[j+1],t)
                    rod(q+Z*.026,b[j].lerp(b[j+1],t)+Z*.026,.069,mat,7)
            if i%2==0:
                rod(a[0]-Y*side*.25,a[0]+Y*side*.16,.107,trim)
                rod(a[0]+Y*side*.16,a[0]+Y*side*.21,.085,gold)
        lip = [edge(i)[0] for i in range(-24,25)]
        tube([b-Z*.39-Y*side*.24 for b in lip],.26,trim)
        tube([b-Z*.18 for b in lip],.174,red)
        tube([b-Z*.33+Y*side*.12 for b in lip],.091,gold)
        tube([b-Z*.465+Y*side*.05 for b in lip],.064,teal)
        tube(lip,.193,gilt)
        for b in lip[::3]:
            tube([b-Z*.2,b-Z*.51-Y*side*.18,b-Z*.77-Y*side*.52,b-Z*.84-Y*side*.94],
                 [.16,.21,.175,.115],red,9)
            box(b-Z*.69-Y*side*.17,(.52,.44,.105),teal)
            rod(b-Z*.54+Y*side*.19,b-Z*.54+Y*side*.26,.078,gilt,8)
            q = b-Z*.41+Y*side*.28
            box(b-Z*.54-Y*side*.1,(.34,.59,.28),red)
            for sign in (-1,1):
                tube([q-Z*.19,q+X*sign*.19,q+X*sign*.29-Z*.06,q+X*sign*.23-Z*.13],
                     [.115,.102,.078,.033],gilt,8)
        for i in (-24,24):
            a,b,c = edge(i)
            k = len(verts)
            verts.extend([a,b,c,p+X*(i/24)*w*.87+Z*h*.24])
            face((k,k+1,k+2,k+3),mat)
            tube(edge(i),.136,gilt)
            q = edge(i)[0]
            tube([q,q+X*i*.013+Z*.13,q+X*i*.02+Z*.56],[.14,.1,.01],gold)
    tube([edge(i)[2] for i in range(-24,25)],.145,gold)


def square():
    group('03 • Hall of the Great Hero and cedar causeway')
    for i in range(-12,13):
        for j in range(-7,8):
            x,y = i*.76+(j%2)*.38,j*.61-6
            if (x/9.2)**2+((y+6)/4.6)**2<1:
                angle = .064*sin(i*5+j*3)
                box((x+.09*sin(j*4),y+.14*sin(x*.65),.045+.009*cos(i+j*6)),
                    (.71+.034*cos(i*7+j),.56,.11),paving,radial(angle),radial(angle+pi/2))
    # Dark mortar sits below the chipped paver shoulders.
    oval(V((0,-6,-.09)),(9.18,4.57,.126),rock[2],48)
    p = V((-6,-4.7,.1))
    flush('Plaza paving')
    for i in range(3):
        box(p+Z*(.1+.2*i),(7.4-i*.48,5.4-i*.4,.2),paving)
    box(p+Z*1.99,(5,2.96,2.8),trim)
    for side in (-1,1):
        for i in range(-5,6):
            box(p+X*i*.43+Y*side*1.5+Z*1.92,(.32,.08,1.97),panes[1] if i%3 else glass)
            box(p+X*i*.43+Y*side*1.56+Z*1.92,(.068,.17,1.97),trim)
        for i in (-3,-1,1,3):
            q = p+X*i+Y*side*1.92
            rod(q+Z*.55,q+Z*3.5,.213,red,16)
            for j in range(3):
                box(q+Z*(2.94+j*.165),(.54+j*.37,.48+j*.25,.14),gold if j==1 else red)
            for sign in (-1,1):
                tip = q+X*sign*.82+Y*side*.42+Z*3.25
                tube([q+Z*2.56,q+X*sign*.37+Z*2.84,tip-Z*.23,tip],
                     [.135,.11,.16,.085],red,8)
                oval(tip-Z*.14,(.12,.14,.12),gold)
                tube([tip-Z*.14,tip-X*sign*.19-Z*.38,tip-X*sign*.39-Z*.34,
                      tip-X*sign*.43-Z*.22,tip-X*sign*.33-Z*.19],[.081,.091,.072,.055,.026],gilt,8)
            for h in (.7,3,3.28):
                rod(q+Z*h,q+Z*(h+.15),.225,gold)
        for h in (.86,2.95):
            box(p+Y*side*1.73+Z*h,(6.42,.11,.093),gold)
        for h in (1.02,1.47,2.31,2.61,2.84,3.29):
            box(p+Y*side*1.62+Z*h,(6.3,.17,.115),trim)
        oval(p+X*side*2.55-Y*2.18+Z*2.54,(.29,.29,.45),red)
    pagoda_roof(p+Z*3.44,4.89,3.42,1.64,teal)
    box(p+Z*4.57,(4.8,1.96,1.42),red)
    pagoda_roof(p+Z*5.18,4.16,2.46,1.96,iron)
    for i in range(-5,6):
        box(p+X*i*.39-Y*1.02+Z*4.99,(.26,.1,.47),gold)
    sign = p-Y*2.63+Z*2.65
    box(sign,(3.74,.18,1.04),iron)
    for side in (-1,1):
        box(sign+Z*side*.49-Y*.1,(3.82,.09,.078),gold)
        box(sign+X*side*1.83-Y*.1,(.08,.09,1.06),gold)
    hall = flush('大雄宝殿 • gilded double eaves')
    hall.scale = (1.04,)*3
    hall.location = -.04*p-X*1.23
    plaque = bpy.data.curves.new('大雄宝殿','FONT')
    plaque.font = bpy.data.fonts.load('/System/Library/Fonts/STHeiti Medium.ttc')
    plaque.body = '大雄宝殿'
    plaque.align_x = plaque.align_y = 'CENTER'
    plaque.size,plaque.extrude = .86,.026
    plaque.materials.append(material('Gold calligraphy',(1,.65,.12),.28,glow=.78))
    lettering = place('Hall inscription',plaque,hall.location+sign*1.04-Y*.115)
    # Bake the four glyphs so the saved scene needs no external font.
    graph = bpy.context.evaluated_depsgraph_get()
    glyphs = bpy.data.meshes.new_from_object(lettering.evaluated_get(graph))
    inscription = place('大雄宝殿',glyphs,lettering.location)
    inscription.rotation_euler.x = pi/2
    bpy.data.objects.remove(lettering,do_unlink=True)
    bpy.data.curves.remove(plaque)
    p = V((-27,-4,1))
    for side in (-1,1):
        q = p+X*side*1.67
        rod(q,q+Z*4.84,.24,red,16)
        rod(q,q+Z*.8,.32,iron)
        oval(q+Z*3.09-X*side*.54,(.25,.25,.4),glass)
    box(p+Z*3.68,(5.36,.35,.28),red)
    box(p+Z*4.36,(5.98,.54,.37),red)
    pagoda_roof(p+Z*4.55,3.36,1,.63,teal)
    flush('Sky-Gate')
    bridge(p+X*3.9+Z*.1,V((-12.3,-4,.1)),-1.55,2,red)
    flush('Vermilion arch')
    p = V((5.15,-6.65,.1))
    for j in range(16):
        oval(p+radial(j*tau/16)+Z*.18,(.26,.25,.22),rock[j%4],7,.12)
    for i in range(9):
        d = radial(i*tau/9)
        rod(p+d*.81+Z*.11,p-d*.26+Z*.55,.114,trim)
        tube([p+d*.38+Z*.2,p+d*.24+Z*.6,p+d*.28+Z*rand(.76,1.58)],
             [.2,.15,.005],light if i%2 else glass)
    for name,pos,energy in [('Hall lanterns',(-7.2,-8.6,2.65),201),('Cedar lantern',(-.47,-5.32,2.43),94)]:
        lamp = bpy.data.lights.new(name,'POINT')
        lamp.energy,lamp.color,lamp.shadow_soft_size = energy,(1,.42,.11),.81
        place(name,lamp,pos)
    lamp = bpy.data.lights.new('Bonfire','POINT')
    lamp.energy,lamp.color,lamp.shadow_soft_size = 235,(1,.27,.045),.65
    place('Firelight',lamp,p+Z*.94)
    seat = V((7.88,-9.14,1.32))
    bough = seat+Z*4.25
    tube([Z*3.32,V((4.6,-2.9,5.35)),bough-X,bough+X*1.2],[.52,.38,.21,.095],oak,12,.16)
    flush('Story circle')
    pivot = bough
    seat = -Z*4.25
    for side in (-1,1):
        rod(seat+X*side*.79,X*side*.79,.059,cream)
    box(seat,(1.98,.68,.21),red)
    box(seat+Z*.125,(2,.71,.065),cream)
    swing = flush('Rope swing')
    swing.location = pivot
    swing.driver_add('rotation_euler',0).driver.expression = '.27*sin((frame-12)*.064)'
    swing.driver_add('rotation_euler',1).driver.expression = '.032*sin((frame-19)*.064)'


def mill():
    p = V((11.6,-3.65,0))
    for course in range(3):
        radius = 1.84-.05*course
        for j in range(16):
            d = radial((j+.5*(course%2))*tau/16)
            box(p+d*radius+Z*(.18+.36*course),(.38*radius,.31,.34),paving,d.cross(Z),d)
    tube([p,p+Z*1.1,p+Z*6.2],[1.82,1.68,1.14],plaster,36,.014)
    for h,r in ((.22,1.84),(3.38,1.58),(6.19,1.36)):
        loop(p+Z*h,r,.14,wood)
    tube([p+Z*6.21,p+Z*8.26],[1.66,.07],tile,24)
    for i in range(9):
        d = radial(i*tau/9)
        u = d.cross(Z)
        post = radial((i+.5)*tau/9)
        rod(p+post*1.69+Z*1.06,p+post*1.18+Z*6.17,.132,trim)
        rod(p+d*1.45+Z*3.41,p+post*1.26+Z*5.78,.078,wood)
        box(p+d*1.61+Z*2.2,(.61,.16,1.16),trim,u,d)
        box(p+d*1.69+Z*2.2,(.45,.04,.97),glass,u,d)
        box(p+d*1.76+Z*1.65,(.86,.47,.15),paving,u,d)
        for sign in (-1,1):
            rod(p+d*1.73-u*.21+Z*(2.2-.41*sign),p+d*1.73+u*.21+Z*(2.2+.41*sign),.034,iron,6)
        for h in (1.66,2.23,2.74):
            box(p+d*1.67+Z*h,(.71,.2,.1),trim,u,d)
        for side in (-1,1):
            box(p+d*1.73+u*side*.27+Z*2.2,(.11,.29,1.15),wood,u,d)
    q = p+Z*5.84-Y*1.94
    rod(q+Y*2,q-Y*.33,.28,wood)
    flush('Flour mill').scale.z = 1.13
    hub = q+Z*(5.84*.13)
    q = V((0,0,0))
    oval(q,(.4,.4,.4),gold)
    linen = material("Backlit linen",(1,.935,.76),rough=.74,texture=(32,.014),glow=.32,leaf=True)
    thread = material('Flax stitching',(.27,.094,.028))
    for i in range(4):
        a = i*pi/2+.52
        d,t = X*cos(a)+Z*sin(a),Z*cos(a)-X*sin(a)
        rod(q,q+d*4.54,.128,wood)
        def cloth(j,f):
            belly = sin(pi*f)*(.47*sin(pi*j/9)+.045*sin(pi*j)**2)
            belly *= 1+.24*cos(pi*f)
            return d*(1.17+j*.37)+t*(.78+j*.092)*f-Y*belly
        for j in (0,3,6,9):
            rod(cloth(j,0)+Y*.04,cloth(j,1)+Y*.04,.058,wood)
            tube([cloth(j,k/5)-Y*.022 for k in range(6)],.036,thread,5)
        for j in range(19):
            for k in range(6):
                verts.append(cloth(j/2,k/5))
                if j and k:
                    n = len(verts)
                    face((n-8,n-2,n-1,n-7),linen,True)
        for j in range(24):
            a = j*9/24
            for f in (.2,.8):
                rod(cloth(a,f)-Y*.036,cloth(a+.24,f+.091)-Y*.036,.043,thread,5)
        for f in (.06,.95):
            tube([cloth(k*.5,f)-Y*.035 for k in range(19)],.037,thread,5)
        tube([cloth(8.38,k/10)-Y*.035 for k in range(11)],.046,red,6)
        rod(cloth(0,1),cloth(9,1),.085,wood)
        rod(d*.42,cloth(0,1),.044,wood)
        rod(cloth(9,0),cloth(9,1),.092,trim)
    rotor = flush('Four linen sails')
    rotor.location = hub
    rotor.scale = (1.12,)*3
    rotor.driver_add('rotation_euler',1).driver.expression = 'frame * 0.024'


aerial_camera = (0,-24,121)
nests = [(-1.04,8.35,5.95,.89),(.057,9.5,10.15,1),(.94,9,6.85,1.08),
         (2.17,8.6,9.55,.91),(3.2,9.55,7.25,1), (4.06,8.35,10.25,.84)]


def village():
    group('04 • Bough houses and northern galleries')
    platforms = []
    for i,(a,r,h,s) in enumerate(nests):
        p = radial(a)*r+Z*h
        cottage(p,a,s*(.96 if i in (0,5) else 1.04))
        platforms.append(p)
        if i in (1,4):
            q = p+Z*3.98-radial(a)*.81
            for sign in (-1,1):
                for offset in (-1.68,.71):
                    b = p+radial(a+pi/2)*sign*2.29+radial(a)*offset
                    rod(b,b+Z*3.47,.135,trim)
                    rod(b+Z*3.47,b+Z*3.74-radial(a+pi/2)*sign*.56,.14,trim)
            cottage(q,a,.86)
        flush('Bough nest %02d'%i)
    for i,p in enumerate(platforms):
        q = platforms[(i+1)%6]
        d = (q-p).normalized()
        d.z = 0
        d.normalize()
        bridge(p+d*2.86,q-d*2.86,.56,1.01,wood)
    flush('Suspended walks')
    wet = material('Wet slate',(.074,.117,.125),.23,(3,.052))
    for i,(x,y,z) in enumerate([(-9,13,-2),(0,16,-3.4),(9,13,-2),(0,15,.18)]):
        p = V((x,y,z))
        a = pi/2-x*.052
        cottage(p,a,.86)
        outward = radial(a)
        if i<3:
            ledge = p-outward*1.86-Z*.91
            oval(ledge,(3.18,2.39,.84),wet,11,.14)
            oval(ledge-outward*.7-Z*.61,(2.62,2.83,.94),rock[2],9,.15)
        for side in (-1,1):
            b = p+radial(a+pi/2)*side*1.76
            anchor = b-outward*3.68-Z*3.1
            tip = b+outward*1.81-Z*.25
            rod(tip,anchor,.21,wood)
            rod(anchor,anchor+Z*3,.23,trim)
            rod(tip,anchor+Z*2.84,.18,trim)
            rod(b-Z*.3,b-Z*1.18,.15,red)
        if i == 3:
            for dx in (-2,2):
                rod(p+X*dx,p+X*dx-Z*3.58,.13,trim)
        flush('Northern lodge %02d'%i)
    for side in (-1,1):
        bridge(V((side*2,16.9,-3.4)),V((side*7.7,14.9,-2)),.64,1,wood)
    # Stair gallery around the east wall joins both levels of the central lodge.
    for j in range(18):
        q = V((2.64,13.72+j*.216,.18-3.58*j/17))
        box(q,(1.08,.25,.13),wood)
        if j%2==0 or j==17:
            rod(q+X*.49,q+X*.49+Z*.85,.052,trim)
    rod(V((3.13,13.72,1.03)),V((3.13,17.392,-2.55)),.072,wood)
    flush('Falls crossings')


def crown_mesh(tone):
    # Lobed sprays share folded leaf geometry.
    for j in range((368,560,377,202)[tone]):
        a = rand(0,tau)
        h = rand(-1,1)
        r = sqrt(1-h*h)*(1+.24*sin((2+tone)*a+h)+.12*cos(5*a-2*h)+.18*cos(a+tone))
        p = (radial(a)*r+Z*(h+.22*cos(3*a+tone)*r+.35*r-1.26*max(0,r-.78)**1.3))*rand(.48,1.04)
        if tone==3:
            p.z -= 1.12*r*r
            p.y *= .54
        p.x += .42*p.y+.24*h
        p.y *= .74+.17*cos(3*a+tone)
        p.z *= .72+.17*sin(2*a+tone)
        p.z += .19*p.x-.36*p.y**2-.39*max(0,r-.81)+.13*sin(5*p.x+tone)
        u = radial(a+rand(-1,1))
        spread = 1.02*(.94+.19*sin(2.4*j))*(1-.54*max(0,r-.72))
        v = Z.cross(u)*rand(.085,.127)*spread
        d = (u+Z*(rand(-.54,.42)-.68*max(0,r-.82)))*rand(.134,.201)*spread
        k = len(verts)
        verts.extend((p-d-Z*.027,p-d*.32-v,p+d*.56-v*.83,p+d-Z*.039,
                      p+d*.56+v*.83,p-d*.32+v,p+Z*.033))
        m = leaves[min(3,max(0,tone+round(1.09*h+1.42*(r-.78)+.11)))]
        for i in range(6):
            face((k+i,k+(i+1)%6,k+6),m,True)
    obj = flush('Spray')
    data = obj.data
    bpy.data.objects.remove(obj,do_unlink=True)
    return data


def limb(points,widths,n=14):
    path,radii = [],[]
    for i,(a,b) in enumerate(zip(points,points[1:])):
        start = (b-points[max(0,i-1)])*.5
        end = (points[min(len(points)-1,i+2)]-a)*.5
        steps = 12 if n>=100 else 4
        for j in range(steps):
            t = j/steps
            path.append(a.lerp(b,t*t*(3-2*t))+t*(1-t)*((1-t)*start-t*end))
            radii.append(widths[i]+(widths[i+1]-widths[i])*t*t*(3-2*t))
    path.append(points[-1])
    radii.append(widths[-1])
    if n<17 and widths[0]<.9:
        tube(path,radii,oak,n,.13)
        return
    # Transport the cross section along major forks so grooves follow the bend.
    fork = n<100
    n = 80 if fork else n
    u,v = X,Y
    rows = []
    for j,(p,r) in enumerate(zip(path,radii)):
        if fork:
            tangent = (path[min(j+1,len(path)-1)]-path[max(0,j-1)]).normalized()
            v = tangent.cross(u if j else tangent.orthogonal()).normalized()
            u = v.cross(tangent)
        row = []
        for i in range(n):
            a = tau*i/n
            phase = a+.102*p.z+.12*sin(.71*p.z)+.044*sin(6*a+.83*p.z)
            groove = max(0,cos(23*phase+1.7*sin(5*phase)))**5
            relief = .055*sin(9*phase)+.035*cos(16*phase)-(.154 if p.z<4 else .096)*groove-.039*max(0,cos(39*phase+.9*sin(3*p.z+7*a)))**6
            row.append(p+(u*cos(a)+v*sin(a))*r*(1+relief))
        rows.append(row)
    loft(rows,oak,True)


def great_oak():
    group('05 • The Great Oak')
    state = rng.getstate()
    sprays = [[crown_mesh(i) for i in (1,2,3,0)] for _ in range(3)]
    rng.setstate(state)
    landmarks = [(V((11.6,-5.59,6)),4.6),(V((0,-4,2)),2.25)]
    landmarks.extend([(V((-7.23,-4.7,6)),3.4),(V((3.9,-6.8,9)),2.9)])
    for a,r,h,s in nests:
        landmarks.append((radial(a)*r+Z*(h+2.6),2.49*s))
    aerial = landmarks+[(V((x,y,z)),1.9) for x,y,z in
                        ((-9,13,1),(0,15,3.2),(9,13,1),(-4.6,16,-1.6),(4.6,16,-1.6))]
    windows = [(roof,(V(eye)-roof).normalized(),clearance*(1.27 if eye==aerial_camera else 1),eye==aerial_camera)
               for eye in (aerial_camera,(22,-89,24),(-3,-118,-13.05),(-3,114,5),
                           (105,-24,11),(-105,-6,11))
               for roof,clearance in (aerial if eye==aerial_camera else landmarks)]

    def tuft(p,r,tone):
        # Slide the spray within reach of its twig. Only trim the remaining intrusion.
        if p.z>16 or (p.y>4 and p.z>8):
            r *= 1.056
        anchor = p
        for step in range(3):
            worst = 0
            for roof,ray,clearance,top in windows:
                delta = p-roof
                depth = delta.dot(ray)
                if depth < -r:
                    continue
                lateral = delta-ray*depth
                gap = clearance-lateral.length
                intrusion = gap+r*(1.14 if top else .88)
                if intrusion>worst:
                    worst = intrusion
                    shift = lateral.normalized() if top else Z
            if not worst:
                break
            if step==2:
                r = max(.48*r,r-.7*worst)
                break
            offset = p-anchor+shift*worst
            p = anchor+offset.normalized()*min(offset.length,.63*r)
        r = min(r,max(.55,(29-p.z)*.86))
        variant = int(abs(3*p.x+7*p.y))%3 if p.z>8 else 0
        ob = place('Sun leaves',sprays[variant][tone],p)
        tier = 0 if p.z<16 else 1 if p.z<21 else 2
        ob.scale = (r*(1.16,1.17,1.06)[tier],r*rand(.79,1.03),r*rand(.62,.85)*(1.04+.14*tier))
        ob.rotation_euler = (rand(-.39,.39),rand(-.27,.24),rand(-1.42,1.37)+.89*sin(p.y))
    spine = [V(p) for p in [(0,0,-.4),(0,0,1.4),(-.74,.2,3.5),(.36,.74,6),
                             (1,-.42,8),(-.58,-.34,11),(-.93,.88,14),(.4,0,17),(0,0,21)]]
    limb(spine,[3.32,2.66,2.04,1.66,1.43,1.21,.99,.74,.21],288)
    for i in range(19):
        a = i*tau/19
        d = radial(a)
        if d.y<-.81:
            continue
        foot = radial(a+.45*sin(3*a))*4.1+Z*.29
        if foot.y < -3:
            foot.x = max(2.96,abs(foot.x))*(1 if foot.x>0 else -1)
        limb([spine[2]+radial(a-.38)*1.43,radial(a-.13)*2.77+Z*1.59,foot,radial(a+.11)*rand(5,6.4)-Z*.14],
             [1.52,1.72,1.18,.18])
        if i in (1,7,10,18):
            path = [foot.lerp(radial(a+.09*sin(5*t))*14.1-Z*.32,t)
                    +Z*(.41*sin(t*9)-.58*t+.35) for t in (j/12 for j in range(13))]
            toe = radial(a-.08)*13.6-Z*2.3
            limb(path+[toe,radial(a+.06)*10.6-Z*5.2],
                 [1.08-.043*j for j in range(13)]+[.47,.054],17)
        limb([d*2.65+Z*1.07,foot+radial(a+1.4)*.52,radial(a+.43)*5.54],[.53,.29,.028])
    for a,r,h,s in nests:
        d = radial(a)
        limb([Z*(h-4),radial(a-.39)*3+Z*(h-3.22+.62*sin(3*a)),radial(a+.22*sin(4*a))*5.7+Z*(h-1.78),
              d*r+Z*(h-.59),d*(r+2)+Z*(h-.38)],[.93,.79,.63,.41,.12])
        side = Z.cross(d)
        limb([radial(a+.22*sin(4*a))*5.7+Z*(h-1.78),
              d*(r-.6)+side*1.72+Z*(h-1.1),d*(r+1.7)+side*2+Z*(h-.26)],
             [.51,.33,.086])
    for i in range(24):
        a = i*tau/24
        path = [p+radial(a+.51*j+.21*sin(j*1.47+i*.28))*r
                for j,(p,r) in enumerate(zip(spine,[3.19,2.58,2.01,1.62,1.41,1.18,.97,.71]))]
        limb(path,[.41,.32,.22,.19,.16,.13,.1,.038],9)
    # Six scaffold forks with open sky between the staggered crowns.
    leaders = []
    for i,(x,y,h,r) in enumerate([(-16,4,13.2,3.12),(-13,7,21.4,3.45),
            (-1,12,14.2,2.46),(10,8,18.6,3.44),(-4,2,25.1,3.96),(16.8,4,13.7,2.93)]):
        tip = V((x+.74*sin(2.3*i),y,h+.81*cos(1.72*i)))
        leaders.append(tip)
        d = V((x,y,0)).normalized()
        side = Z.cross(d)
        base = Z*min(19,h-6.4)
        b = base.lerp(tip,.64)+side*(1.15+1.32*sin(i*4))-Z*(.41+1.44*cos(i*2))
        elbow = base.lerp(b,.46)-side*1.83-Z*(.26+.84*sin(i*2))
        limb([base,elbow,b,tip-d*1.3-Z*1.56,tip],[1.15,.78,.48,.32,.1],17)
        limb([base-Z*2.4,base+d*.93-Z*1.11,elbow-side*.54,elbow.lerp(b,.68)],
             [.58,.54,.29,.046],12)
        if i in (1,3,4):
            high = tip+X*(1.8+sin(i))+Z*(2.32+1.04*cos(i*2))
            limb([tip,tip.lerp(high,.55)-X*.62,high],[.25,.14,.034],9)
            state = rng.getstate()
            tuft(high,r*.54,1)
            tuft(high+X*1.46+Z*.32,r*.32,1)
            rng.setstate(state)
        # Broad leaders, lateral fans and small pendulous sprays.
        tuft(tip,r*(1.06 if h>20 else .97),i%2)
        tuft(b.lerp(tip,.68)-Z*.31+side*.82,r*.72,0)
        tuft(tip+d*r*.53+Z*(1.26*sin(i*4)-.44),r*.65,1)
        tuft(b.lerp(tip,.36)+Z*(1.38+.92*sin(i))-side*.9,r*.61,3)
        tuft(tip-d*r*.83+side*r*.48+Z*1.46,r*.68,1)
        for j in range(5):
            q = tip+side*rand(-r,r)+d*rand(-1,1.4)+Z*rand(-1.65,2.45)
            if j==0:
                q = b+side*1.93+Z*1.96
            if any((q.xy-(radial(a)*radius).xy).length<2.85 for a,radius,_,_ in nests):
                q += side*2.6
            if j==4 and i in (0,1,3,5):
                q = tip+d*(3.55+.69*sin(i))-side*1.4-Z*(2.52+1.05*cos(i))
            fork = b.lerp(q,.56)-Z*(.86+.47*cos(3*j+i))+side*(.94*sin(i+j))
            limb([b,fork,q],[.31,.17,.038],10)
            if j in (1,3):
                bud = fork.lerp(q,.54)+side*(1.1 if j==1 else -1.3)-Z*(1.2 if d.dot(q)>13 else -.58)
                limb([fork,fork.lerp(bud,.6)+Z*.36,bud],[.115,.068,.013],7)
                state = rng.getstate()
                tuft(bud,.88+.21*cos(i+j),i%2)
                rng.setstate(state)
            tuft(q,r*rand(.39,.61),int(q.z>h))
            spur = fork+side*(-1)**j*1.23+Z*rand(.66,1.64)
            limb([fork,spur-Z*.55,spur],[.14,.08,.021],8)
            tuft(spur,r*rand(.17,.29),i%2)
            if j%2==0:
                twig = spur+side*(1.15*cos(i+j))+d*.84+Z*.63*sin(i*3+j)
                limb([spur,spur.lerp(twig,.52)+Z*.18,twig],[.065,.041,.012],6)
                state = rng.getstate()
                tuft(twig,.51+.13*cos(i+j),1)
                rng.setstate(state)
        # Tapered pendant shoots on the exposed edge of each fan.
        if d.dot(tip)>10:
            state = rng.getstate()
            for j in range(3):
                root = tip+side*r*(j-1)*.52
                arch = root+d*r*.56+Z*.32
                end = arch+d*rand(.48,1.21)-Z*rand(1.25,3.89)
                limb([tip,root+d*.43,arch,end],[.12,.097,.062,.012],7)
                for k in range(3):
                    q = arch.lerp(end,k*.5)+side*.18*sin(i+j+k)
                    shoot = place('Sunlit tips',sprays[j][2],q)
                    s = (1.12-.26*k)*rand(.72,1.21)
                    shoot.scale = (s,.86*s,1.18*s)
                    shoot.rotation_euler = (.28*sin(j),.21*k,d.to_track_quat('X','Z').to_euler().z)
            rng.setstate(state)
        if i in (0,2,5):
            for j in range(18):
                q = tip+side*rand(-1.67,1.67)+d*rand(.6,1.8)
                length = rand(4.4,10.3) if i!=2 else rand(3.4,8.3)
                if j%4==0:
                    for k in range(3):
                        spray = place('Trailing oak',sprays[j%3][k%2],q-Z*(.52*k)+side*.21*sin(j+k))
                        spray.scale = (.63-.14*k,.46-.09*k,.85-.12*k)
                        spray.rotation_euler = (.23,.63,j*2.4)
                def vine(t):
                    return q-Z*length*t+side*(.32*sin(5*t+j)*t)+d*.39*t*t
                tube([vine(k/8) for k in range(9)],.028,leaves[0],5)
                for k in range(10):
                    t = k/10
                    w = .31-.23*t
                    oval(vine(.32+.68*t)+X*.09*sin(k),(w,w,.22),violet[k%2],5,.17)
    # Keep the middle crowns offset from the upper leader and rear gallery.
    state = rng.getstate()
    for i,(x,y,z,r) in enumerate([(-14,5,15,2.5),(-7,4,21.2,3.3),
            (-4,1,19.6,2.6),(1,3,24,3.2),(6,6,19.2,3.1),
            (14,5,14.9,2.8),(-6,9,15,2.4),(1,11,14.6,2.2)]):
        q = V((x,y,z))
        base = spine[6 if z<20 else 7]
        side = Z.cross(q-base).normalized()*(-1)**i
        elbow = base.lerp(q,.64)+side*(1.2+.8*sin(i))-Z*1.62
        limb([base,base.lerp(elbow,.48)-Z*.6,elbow,q],[.56,.39,.23,.05],12)
        tuft(q,r*(.94+.28*sin(i*3.7)),i%2)
        tuft(elbow.lerp(q,.62)-Z*.65,r*.76,3)
        tuft(q-side*r*.52+Z*.84,r*.84,1)
        arch = q+side*r*.68+Z*.46
        end = arch+side*.81-Z*(1.84+.69*sin(3*i))
        limb([elbow,q-Z*.46,arch,end],[.19,.13,.067,.013],8)
        for k in range(3):
            tuft(arch.lerp(end,k*.5),r*(.56-.14*k),2)
    # Overlapping sprays follow the upper forks across the north gallery.
    for i in range(11):
        q = V(((i-5)*2.46,6.8+2.1*cos(i*1.32),22.6-.71*abs(i-5)+1.24*sin(i*2)))
        base = spine[7].lerp(q,.47)-Z*.8
        limb([spine[7],base,q],[.33,.21,.038],9)
        tuft(q-Z*1.48,2.34,3)
        tuft(q,2.65,i%2)
        tuft(q+Y*1.34+Z*1.36,1.49,2)
    # Emerald inner whorls bridge the gaps between the six radial fans.
    for i in range(7):
        d = radial(i*tau/7)
        q = spine[7]+d*(3.1+.72*cos(3*i))+Z*(3.15+1.34*sin(4*i))
        tuft(q,1.95,3)
        tuft(q+d*1.36+Z*1.45,1.72,1)
        tuft(q+d*2.16-Z*.62,1.25,2)
    for sign in (-1,1):
        root = leaders[1 if sign<0 else 3]
        for j in range(3):
            q = V((sign*(12.6+2.12*j),1.6+1.26*sin(4*j),21.7-1.74*j+.66*sign))
            limb([root,root.lerp(q,.56)+Z*.84,q],[.31,.19,.038],10)
            tuft(q-Z*1.36,2.15,3)
            tuft(q,2.58,j%2)
            tuft(q+X*sign*1.8-Y*.75-Z*.38,1.84,1)
    # Near-side fans fill the crown in profile, above the south gables.
    for i in (0,2,3,5,6):
        q = V(((i-3)*3.62,-3.6+1.36*cos(i*3),20.8-1.05*abs(i-3)+2.24*sin(i*4)))
        elbow = spine[7].lerp(q,.64)-Z*1.34
        limb([spine[7],elbow,q],[.42,.27,.05],11)
        tuft(q-Z*1.36,2.74,3)
        tuft(q,2.52,i%2)
        tuft(q-Y*1.69+X*.93+Z*.71,1.51,1)
        tuft(q-Y*2.3-Z*.89,1.68,2)
    # Three overlapping leaders across the hollow, above the balcony sightlines.
    for i,(x,y,h,r) in enumerate(((-8.4,3.5,19.4,3.7),(-1.1,1.1,24.6,4.2),(7.1,4.3,18.9,3.7))):
        apex = V((x,y,h))
        base = spine[6+i%2]
        tuft(apex-Z*1.75,r*.86,3)
        tuft(apex,r,0)
        for j in range(5):
            d = radial(j*tau/5+i*.91)
            side = Z.cross(d)
            tip = apex+d*r*(.71+.14*sin(j*4+i))+Z*(1.25*sin(j*2+i)+.48)
            elbow = base.lerp(tip,.62)+side*1.34-Z*.88
            limb([base,base.lerp(elbow,.58)-side*.82,elbow,tip-d*.86-Z*.75,tip],
                 [.46,.36,.24,.13,.025],11)
            tuft(tip,r*.58,1 if j%3 else 0)
            end = tip+d*1.04+side*.62-Z*(1.42+.83*cos(j+i))
            limb([tip,tip+d*.77+Z*.22,end],[.11,.073,.012],7)
            tuft(end,r*.32,2)
    rng.setstate(state)
    flush('Twisted bole and scaffold limbs')
    p = V((0,-3.32,1.43))
    for sign in (-1,1):
        limb([V((-.38,-1.32,4.9)),p+X*sign*.84+Z*1.53+Y*.66,
              p+X*sign*1.66+Z*.46,p+X*sign*1.83-Z*.81-Y*.24,
              p+X*sign*2.45-Y*1.62-Z*1.36],[.67,.59,.47,.62,.075])
        for j in range(3):
            box((sign*(1.39-j*.24),-3.61-j*.42,.15),(.54,.41,.24),paving)
    rod(p+Y*1.58,p,1.56,oak,48)
    loop(p-Y*.08,1.59,.235,oak,X,Z)
    for j in range(13):
        a = pi*j/12
        outward = X*cos(a)+Z*sin(a)
        box(p+outward*1.73-Y*.19,(.42,.46,.46 if j==6 else .32),paving,
            X*sin(a)-Z*cos(a),Y,outward)
    door_glow = material('Cedar threshold',(1,.47,.095),glow=3.0)
    rod(p,p-Y*.11,1.29,door_glow,48)
    for j in range(-6,7):
        h = sqrt(1.14**2-(j*.171)**2)
        box(p-Y*.16+X*j*.171,(.153,.118,h*2),wood)
    loop(p-Y*.14,1.37,.145,trim,X,Z)
    loop(p-Y*.23,1.16,.087,gilt,X,Z)
    for h in (-.51,.43):
        box(p-X*.74-Y*.245+Z*h,(.63,.06,.105),iron)
        for x in (-.96,-.53):
            oval(p+X*x-Y*.29+Z*h,(.044,)*3,gold)
    oval(p+X*.69-Y*.29,(.153,.121,.153),gold)
    rod(p+Z*.46-Y*.22,p+Z*.46-Y*.26,.302,door_glow,32)
    loop(p+Z*.46-Y*.27,.312,.048,trim,X,Z)
    for i in range(2):
        box((0,-3.87-i*.54,.22-i*.092),(2.48+i*.31,.66,.18),paving)
    for side in (-1,1):
        q = p+X*side*1.65-Y*.65+Z*.51
        rod(q+Y*.69+Z*.46,q+Z*.46,.067,trim)
        tube([q-Z*.32,q-Z*.23,q+Z*.24,q+Z*.42],[.14,.23,.23,.12],light,12)
        for h in (-.27,.28):
            loop(q+Z*h,.214,.053,gold)
        lamp = bpy.data.lights.new('Porch flame','POINT')
        lamp.energy,lamp.color,lamp.shadow_soft_size = 29,(1,.58,.26),.49
        place('Cedar sconce',lamp,q-Y*.23)
    for i in range(12):
        center = V((-1.42*sin(i*.45),-4.98-i*.64,.124 if i<9 else .06))
        for side in (-1,1):
            oval(center+X*side*.52,(.68,.43,.108),paving if i%3 else rock[3],9,.08)
    for side in (-1,1):
        for j in range(7):
            q = V((side*(1.91+.39*sin(j*2.4)),-4.49-.19*j,.12))
            tip = q+Z*(.21+.12*cos(j*3))+X*.09*side
            rod(q,tip,.026,moss,5)
            oval(tip,(.105,.093,.083),cream if j%3 else gold,6)
    flush('The round cedar door')
    for i in range(265):
        p = radial(rand(0,tau))*rand(10.9,13.55)
        if (p.y<-9 and abs(p.x)<2) or (p-V((11.6,-3.65,0))).length<2 or (p.x<-10 and abs(p.y+4)<1.4) or (p.y>10 and abs(abs(p.x)-5)<1.3):
            continue
        r = rand(.23,.84)
        tuft(p+Z*r*.2,r,0)
        for j in range(3):
            oval(p+radial(j*2)*r*.4+Z*r*.73,(.083,.082,.09),rng.choice(flowers),5)
    flush('Rim wildflowers')


def regatta():
    for i in range(5):
        scale = (2.29,1.62,1.84,1.51,1.73)[i]
        p = V((0,0,0))
        oval(p,(.44,.26,.24),cream if not i else gold)
        oval(p+X*.29+Z*.346,(.207,)*3,teal if not i else gold)
        oval(p+X*.51+Z*.31,(.159,.112,.069),tile)
        for side in (-1,1):
            oval(p+X*.38+Y*.174*side+Z*.39,(.041,)*3,iron)
            oval(p-X*.08+Y*.2*side,(.26,.093,.146),cream)
        duck = flush('Pond procession')
        duck.scale = (scale,)*3
        duck.location = ((-9.6,-12.9,-15.8,-19.2,-22.4)[i],(-54,-51.8,-54.4,-52.7,-54.1)[i],SEA+.12)
        duck.rotation_euler.z = (.09,-.28,.38,.18,-.12)[i]
        wake(duck,.35*scale)
    box((0,0,-.14),(3.5,.91,.16),wood)
    for j in range(5):
        for side in (-1,1):
            path = [V((i*.48,side*(1-(i/5)**2)*(.56+j*.093),j*.15+.28*(i/5)**4-.23))
                    for i in range(-5,6)]
            tube(path,.105,wood if j<4 else gilt)
    for x in (-1,0,1):
        box((x,0,.23),(.39,1.42,.13),wood)
    for side in (-1,1):
        rod(X*.4,X*(-1.4)+Y*side*2.33,.071,trim)
        box((-1.4,side*2.33,0),(.63,.28,.09),wood)
    beacon = material('Skiff lantern',(1,.48,.075),glow=6)
    strength = beacon.node_tree.nodes['Principled BSDF'].inputs['Emission Strength']
    for frame,value in ((1,6),(26,14),(55,4)):
        strength.default_value = value
        strength.keyframe_insert(data_path='default_value',frame=frame)
    rod(X*.85,X*.85+Z*1.08,.052,trim)
    box((.85,0,.96),(.41,.41,.57),beacon)
    box((.85,0,1.27),(.52,.52,.08),red)
    boat = flush('Lantern skiff')
    boat.scale = (1.83,)*3
    boat.location = (12.6,-50,SEA+.09)
    boat.rotation_euler.z = -.32
    wake(boat,1.64)


def wake(ob,w):
    for side in (-1,1):
        for j in range(2):
            tube([V((-w*(1+i*.46),side*w*(1+i*.21+j*.26),.0)) for i in range(11)],
                 [(.083+.022*w)*(1-i/11)*(.84+.26*cos(i*2+j)) for i in range(11)],foam,4)
    trail = flush('Feathered wake')
    start,y0 = ob.location.xy
    yaw = ob.rotation_euler.z
    trail.rotation_euler.z = yaw
    # Absolute shape keys advance ten units per four-frame sample.
    for frame in range(1,242,4):
        run = (frame-1)*.035
        x,y = start+run*cos(yaw),y0+run*sin(yaw)
        def surface(a,b):
            phase = .058*(frame-1)
            return swell(a,b)+.038*cos(swell_phase(a,b)+phase)+.024*sin(.73*a-.49*b-phase)
        ob.location = (x,y,surface(x,y)+(.37*w if w<1 else .17))
        ob.rotation_euler.x = (surface(x,y+w)-surface(x,y-w))/(2*w)
        ob.rotation_euler.y = (surface(x-2*w,y)-surface(x+2*w,y))/(4*w)
        ob.keyframe_insert(data_path='rotation_euler',frame=frame)
        ob.keyframe_insert(data_path='location',frame=frame)
        trail.location.x = x
        trail.location.y = y
        trail.keyframe_insert(data_path='location',frame=frame)
        wave = trail.shape_key_add(name='Wake on swell',from_mix=False)
        if frame==1:
            keys = trail.data.shape_keys
            keys.use_relative = False
            keys.driver_add('eval_time').driver.expression = '(frame-1)*2.5'
        wave.interpolation = 'KEY_LINEAR'
        for point,vertex in zip(wave.data,trail.data.vertices):
            a,b,z = vertex.co
            point.co.z = z+surface(x+a*cos(yaw)-b*sin(yaw),y+a*sin(yaw)+b*cos(yaw))+.074


def flight():
    for i in range(4):
        if i:
            for sign in (-1,1):
                k = len(verts)
                verts.extend([(1,0,0),(-.88,1.05*sign,.21),(-.61,.08*sign,0),(-.61,0,-.5)])
                face((k,k+1,k+2),cream)
                rod(V((.86,.078*sign,.016)),V((-.78,.994*sign,.199)),.035,red,4)
                face((k,k+2,k+3),gold)
            ob = flush('Folded glider')
        else:
            silk = material('Scarlet courier silk',(.94,.032,.008),.36,glow=.34)
            for k in range(17):
                q = X*(.21-.217*k)+Z*(.94+.12*sin(k*.73))+Y*.13*sin(k*.47)
                w = .21+.056*cos(k*.8)-.006*k
                n = len(verts)
                verts.extend((q-Z*w,q+Z*w+Y*.06))
                if k:
                    face((n-2,n,n+1,n-1),silk if k!=14 else gold)
            scarf = flush('Courier scarf')
            scarf.shape_key_add(name='Basis')
            flutter = scarf.shape_key_add(name='Flutter')
            for pt in flutter.data:
                pt.co.z += max(0,-pt.co.x)*.15*cos(pt.co.x*4)
                pt.co.y += max(0,-pt.co.x)*.19*sin(pt.co.x*3)
            flutter.slider_min = -1
            flutter.driver_add('value').driver.expression = 'sin(frame*.41)'

            rod(-X*1.75,X*1.67,.093,wood)
            tube([-X*2.31,-X*1.16],[.38,.09],gold,12,.19)
            for j in range(9):
                flare = (Y*cos(j*tau/9)+Z*sin(j*tau/9))*.39
                tube([-X*1.34,-X*2.14+flare*.79,-X*(2.46+.18*cos(j))+flare],
                     [.048,.09,.018],wood if j%2 else gold,5)
            coat = material('Courier turquoise',(.009,.53,.65),.42,glow=.56)
            torso = len(verts)
            tube([Z*.04,Z*.93+X*.26],[.46,.24],coat,12)
            tube([Z*.74+X*.21,Z*.95+X*.26],[.36,.29],gilt,12)
            oval(X*.33+Z*1.24,(.31,.29,.34),plaster)
            oval(X*.29+Z*1.48,(.65,.59,.091),silk)
            tube([X*.3+Z*1.49,-X*.19+Z*2.25],[.41,.025],silk)
            for sign in (-1,1):
                d = Y*sign
                tube([d*.21+Z*.8,d*.37+X*.47+Z*(.49+.12*sign),X*(.83+.11*sign)],[.13,.1,.074],coat)
                tube([d*.23+Z*.17,d*.39+X*(.42+.14*sign)-Z*.23,d*.38-X*(.27+.24*sign)-Z*(.74+.13*sign)],[.17,.13,.096],trim)
            ob = flush('Rowan • courier of the grove')
            ob.shape_key_add(name='Basis')
            lean = ob.shape_key_add(name='Lean into turn')
            for k in range(torso,len(lean.data)):
                q = lean.data[k].co
                q.x += .32*max(0,q.z)+.39*min(0,q.z)
                q.y += .28*q.z
            lean.driver_add('value').driver.expression = '.5+.5*sin(frame*.079)'
            scarf.parent = ob
            key = bpy.data.lights.new('Courier skylight','POINT')
            key.energy,key.color,key.shadow_soft_size = 124,(1,.77,.46),1.18
            key.specular_factor = 0
            place('Hat and scarf light',key,(1.7,-1.66,2.57)).parent = ob
            for axis,amount in enumerate((.32,.28)):
                scarf.driver_add('location',axis).driver.expression = f'{amount}*(.5+.5*sin(frame*.079))'
        previous = None
        ob.scale = (1.08,)*3 if i else (1.29,)*3
        route = [(23.6,-10.5,10.85),(22.4,-3,10.6),(21.9,4,10.3),(20.7,12,9.6),(15,17,11.4),
                 (7,17,12),(-4,16,12),(-11,17,11),(-22,15,9.6),(-24,3,7.6),
                 (-23,-3,6.4),(-24,-9,5.8),(-19,-15,6.2),(0,-15,9),(14,-15,8.3)]
        route.append(route[0])
        for j,point in enumerate(route):
            # Hold the east arc through the approach and cross south as the camera rises.
            frame = min(240,1+j*16) if i else (1,25,49,68,80,91,102,113,129,145,177,205,217,225,233,240)[j]
            if i:
                # Fan out into clear sky on either side of the opening shot.
                leg,t = divmod(j*1.2+(.6,15.6,5.3)[i-1],3)
                leg = int(leg)
                a,r,h,_ = nests[(leg+2*i)%6]
                b,r2,h2,_ = nests[(leg+2*i+1)%6]
                turn = (b-a)%tau
                t /= 3
                a += turn*t
                bow = (1.4,3.9,1.96)[i-1]
                radius = 3.55+r+(r2-r)*t+bow*sin(pi*t)
                height = 4.7+h+(h2-h)*t+1.64*sin(pi*t)+.68*sin(t*tau+i)
                # Fan out beyond the northern canopy in the waterfall tracking shot.
                sweep = max(0,1-abs(frame-(114+12*i))/32)
                opening = max(0,1-min(j,15-j)/2)**2
                radius += 2.4*sweep+1.11*i+(9,19,5.5)[i-1]*opening
                height += (2.6,1.9,.35)[i-1]*opening
                # Dip between neighboring balconies on the reverse tracking pass.
                gap = sweep*sin(pi*t)**4
                radius -= 7.4*gap
                height -= (3.4+1.5*(i-1))*gap
                height += (i-2)*(2.2+1.25*sweep)
                ob.location = radial(a)*radius+Z*height
                ob.location.y *= .79
                if i==1:
                    ob.location = ob.location.lerp(V((-22,-17,12.8)),opening)
                velocity = radial(a+pi/2)*radius*turn+radial(a)*(r2-r+pi*bow*cos(pi*t))+Z*(h2-h+1.64*pi*cos(pi*t)+.68*tau*cos(t*tau+i))
                velocity.y *= .79
                rot = velocity.to_track_quat('X','Z').to_euler()
            else:
                ob.location = point
                direction = V(route[(j+1)%15])-V(route[(j-1)%15])
                rot = direction.to_track_quat('X','Z').to_euler()
            if i:
                rot.x += (-1)**i*(.31+.19*i+.49*sin(j*(.81+.18*i)+i)+.56*gap)
            else:
                incoming = (V(route[j])-V(route[(j-1)%15])).normalized()
                outgoing = (V(route[(j+1)%15])-V(route[j])).normalized()
                rot.x += max(-.88,min(.96,1.23*incoming.cross(outgoing).z+.15*cos(tau*j/15)))
            if previous is not None:
                rot.make_compatible(previous)
            ob.rotation_euler = previous = rot
            ob.keyframe_insert(data_path='location',frame=frame)
            ob.keyframe_insert(data_path='rotation_euler',frame=frame)


def festival():
    group('06 • Balloon regatta')
    regatta()
    flight()
    for i,(x,y,z,r) in enumerate([(-36,11,23,2.94),(27.5,1,24,2.61),(37,8,20,1.82)]):
        p = V((x,y,z))
        colors = [(red,cream),(teal,cream),(gold,red)][i]
        rows = []
        for s,h in [(.19,-1.49),(.32,-1.23),(.67,-.78),(.9,-.39),(1,.04),
                    (.94,.46),(.77,.77),(.49,.96),(.12,1.07)]:
            rows.append([p+r*(radial(j*tau/96)*s*(1-.046*cos(j*tau/6))+Z*h) for j in range(96)])
        loft(rows,lambda j,k: gold if j==0 else colors[k//6%2],True)
        q = p-Z*r*1.99
        box(q,(r*.38,r*.38,r*.28),wood)
        for j in range(4):
            d = radial(pi/4+j*pi/2)
            rod(q+d*r*.24,p+d*r*.19-Z*r*1.49,.034,trim)
        oval(p-Z*r*1.51,(.18,.18,.29),light)
        flush('Silk aerostat %d'%i)
    silk = material('Rice paper',(1,.314,.046),glow=3.85)
    lanterns = []
    for x,y,z,count,angle in [(-19,-12,3.6,5,.89),(18,-16,1,3,.63),
                              (17,19,4,7,-.49),(-18,9,6,4,.82)]:
        for j in range(count):
            t = j/(count-1)
            lanterns.append(V((x,y,z))+radial(angle)*(t**1.45-.5)*count*1.16+
                            radial(angle+pi/2)*1.06*sin(j*2.4+x)+
                            Z*(1.37*sin(t*pi+angle)+t*3.74+rand(-.83,.83)))
    assert len(lanterns)==19
    for i,anchor in enumerate(lanterns):
        p = V((0,0,0))
        tube([p,p+Z*.16,p+Z*.56,p+Z*.72],[.174,.261,.26,.21],silk,12)
        for j in range(6):
            d = radial(j*tau/6)
            tube([p+d*.174,p+Z*.16+d*.261,p+Z*.56+d*.26,p+Z*.72+d*.21],.019,trim,4)
        loop(p,.18,.049,red)
        loop(p+Z*.72,.21,.052,red)
        oval(p+Z*.045,(.13,.13,.095),light)
        tail = radial(i*2.4)
        tube([p,p-Z*.31,p+tail*.41-Z*.59,p+tail*.73-Z*.67],[.034,.062,.051,.009],red,5)
        ob = flush('Wishing lantern %02d'%i)
        lamp = bpy.data.lights.new('Silk glow','POINT')
        lamp.energy,lamp.color,lamp.shadow_soft_size = 66,(1,.39,.092),.88
        glow = place('Lantern spill',lamp,p-Z*.16)
        glow.parent = ob
        ob.scale = (1.48 if anchor.y<0 else 1.65,)*3
        drift = V((rand(.54,1.45),.36,rand(1.8,3.7)))
        for frame in (1,41,81,121,161,201,240):
            t = (frame-1)/239
            phase = i*2.4+t*(6+i%4)
            ob.rotation_euler.z = .19*sin(phase)
            ob.keyframe_insert(data_path='rotation_euler',frame=frame)
            lift = max(0,min(1,(frame-158-6*(i%5))/52))
            ob.location = anchor+drift*t+(anchor.normalized()*3+Z*2)*lift*lift*(3-2*lift)+V((.44*sin(phase),.23*cos(phase),.37*sin(phase*1.4)))
            ob.keyframe_insert(data_path='location',frame=frame)


def cameras():
    group('07 • Cinema')
    def shot(name,pos,target,lens):
        data = bpy.data.cameras.new(name)
        data.lens,data.clip_end = lens,2000
        ob = place(name,data,pos)
        ob.rotation_euler = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
        return ob
    shot('Cam_Grand',(22,-89,24),(-1,0,8.45),30.5)
    shot('Cam_Ocean',(-3,-118,-13.05),(.5,0,6.35),35.8)
    shot('Cam_Back',(-3,114,5),(0,4,4.35),30.8)
    shot('Cam_Top',aerial_camera,(0,2.7,8),38.5)
    shot('Cam_East',(105,-24,11),(0,0,6),28)
    shot('Cam_West',(-105,-6,11),(0,0,6),25)
    hero = shot('Hero Flythrough',(0,-90,7),(0,0,6),32)
    for frame,label in [(1,'Ocean arrival'),(65,'Illuminated cedar threshold'),
                        (113,'Waterfall reveal'),(185,'Canopy ascent')]:
        scene.timeline_markers.new(label,frame=frame)
    # Frame the canopy and roof edges independently of their large combined boxes.
    bpy.context.view_layer.update()
    def corners(name):
        obj = bpy.data.objects[name]
        return [obj.matrix_world @ V(c) for c in obj.bound_box]
    crown = [point for ob in scene.objects
             if ob.name.startswith(('Sun leaves','Sunlit tips','Trailing oak')) and ob.location.z>8
             for point in corners(ob.name)]
    hall = bpy.data.objects['大雄宝殿 • gilded double eaves']
    roof = [hall.matrix_world @ V((-6+sign*x,-4.7+y,z))
            for sign in (-1,1) for x,y,z in ((2.88,0,7.74),(4.68,-2.46,6.72),(4.68,2.46,6.72))]
    hub = bpy.data.objects['Four linen sails'].location
    sweep = [hub+5.55*(X*cos(i*tau/32)+Z*sin(i*tau/32)) for i in range(32)]
    protected = [('oak crown',crown),('temple roof',roof),('windmill',corners('Flour mill')+sweep)]
    previous = None
    rear_subjects = [point for ob in scene.objects
                     if ob.name.startswith(('Free fall','Feathered spray','Northern lodge'))
                     for point in corners(ob.name)]
    # Carry forward motion across the cuts, with a softer approach to the door.
    beats = [
        (1,64,(-6,-118,-10.6),(5,-105,-12),(1,0,3.6),(0,0,4.9)),
        (65,112,(2.8,-21,3.21),(.04,-11.6,1.68),(0,-3,2.7),(0,-3.31,1.58)),
        (113,184,(35,94,9),(-30,106,16),(-2,9,4),(1,7,4.8)),
        (185,240,(-9,121,48),(0,23,121),(0,7,4),(0,1,8))]
    for first,last,start,end,look,finish in beats:
        for frame in range(first,last+1):
            t = (frame-first)/(last-first)
            t = .16*t+.84*t*t*(3-2*t)
            pos = V(start).lerp(V(end),t)
            if first==1:
                pos.x += 1.32*sin(pi*t)
            if first==65:
                pos.x += .76*sin(pi*t)
                hero.data.lens = 43-3*t*t
            if first==113:
                pos.y += 4*sin(pi*t)
                hero.data.lens = 26+1.4*sin(pi*t)
                pos.z += 2.1*sin(pi*t)
            if first==185:
                pos.z += 17*sin(pi*t)
                pos.x -= 13*sin(pi*t)
                hero.data.lens = 32+5*t*t*(3-2*t)-3*sin(pi*t)
            hero.location = pos
            view = (V(look).lerp(V(finish),t)-pos).to_track_quat('-Z','Y')
            if first!=65:
                # Fit the wide moves to the rotating sail envelope and highest sprays.
                right,up,forward = view @ X,view @ Y,view @ (-Z)
                aspect = scene.render.resolution_x/scene.render.resolution_y
                subjects = protected+[('falls',rear_subjects)] if first==113 else protected
                extent = max(max(abs(d.dot(right)),abs(d.dot(up))*aspect)/d.dot(forward)
                             for _,points in subjects for p in points for d in (p-pos,))
                hero.data.lens = min(32 if first==1 else hero.data.lens,.47*hero.data.sensor_width/extent)
            hero.data.keyframe_insert(data_path='lens',frame=frame)
            rot = view.to_euler()
            if previous is not None:
                rot.make_compatible(previous)
            previous = rot
            hero.rotation_euler = rot
            hero.keyframe_insert(data_path='location',frame=frame)
            hero.keyframe_insert(data_path='rotation_euler',frame=frame)
    scene.camera = hero
    # Check projected bounds on the actual interpolated camera, including the basket.
    deps = bpy.context.evaluated_depsgraph_get()
    scene.frame_set(1)
    balloons = [corners('Silk aerostat %d'%i) for i in range(3)]
    gate = corners('Sky-Gate')+corners('Sky-Gate crag')
    procession = [ob for ob in scene.objects if ob.name.startswith(('Pond procession','Lantern skiff'))]
    planes = [ob for ob in scene.objects if ob.name.startswith('Folded glider')]
    door_samples = [V((0,-3.55,1.43))]+[V((cos(a),-3.55,1.43+sin(a))) for a in (i*tau/8 for i in range(8))]
    doorway = [V((x,-3.55,z)) for x in (-1.6,1.6) for z in (.2,3)]
    fixed = [bpy.data.objects['Cam_'+label] for label in ('Grand','Ocean','Back','Top','East','West')]
    # Cache static bounding boxes. Confirm projected overlaps with a mesh ray
    # so gaps between individual leaves remain valid sightlines.
    scenery = []
    for ob in scene.objects:
        canopy = ob.name.startswith(('Sun leaves','Sunlit tips','Trailing oak')) and ob.location.z>8
        if canopy or ob.name.startswith(('Bough nest','Northern lodge','Flour mill','大雄宝殿 •','Twisted bole')):
            scenery.append((ob,corners(ob.name),ob.matrix_world.inverted(),canopy))
    projected = {}
    warnings = {}
    def check(cam,rider,wings):
        projection = cam.calc_matrix_camera(deps,x=scene.render.resolution_x,y=scene.render.resolution_y) @ cam.matrix_world.inverted()
        def bounds(points):
            clip = [projection @ p.to_4d() for p in points]
            screen = [(p.x/p.w*.5+.5,p.y/p.w*.5+.5) for p in clip if p.w>0]
            return [(min(axis),max(axis)) for axis in zip(*screen)] or None
        def overlap(a,b):
            return a and b and all(max(x,u,0)<=min(y,v,1) for (x,y),(u,v) in zip(a,b))
        def flag(label):
            if cam==hero or scene.frame_current==1:
                raise ValueError(f'{label} in {cam.name} at {scene.frame_current}')
            warnings.setdefault((cam.name,label),set()).add(scene.frame_current)
        targets = []
        if cam in fixed or not 65<=scene.frame_current<=112:
            targets = [('rider',bpy.data.objects['Rowan • courier of the grove'].location+Z)]
            if cam==hero or cam not in projected:
                projected[cam] = [(ob,bounds(box),inv,inv @ cam.location,leaf)
                                  for ob,box,inv,leaf in scenery]
        if cam in fixed:
            targets.extend((f'wing {i}',ob.location) for i,ob in enumerate(planes))
            targets.append(('swing',bpy.data.objects['Rope swing'].matrix_world @ (-Z*4.25)))
            targets.extend((ob.name,ob.location) for ob in procession)
            if scene.frame_current==1:
                targets.extend((f'balloon {i}',sum(box,V((0,0,0)))/8) for i,box in enumerate(balloons))
                for ob,box,_,leaf in scenery:
                    if not leaf and not ob.name.startswith('Twisted bole'):
                        center = sum(box,V((0,0,0)))/8
                        targets.extend((ob.name,center.lerp(point,.65)) for point in (box[0],box[6]))
                targets.append(('door',V((0,-3.55,1.43))))
                for label,points in [('gate',gate),('door',doorway),('oak',corners('Twisted bole and scaffold limbs'))]:
                    rect = bounds(points)
                    if not rect or not all(.015<=a and b<=.985 for a,b in rect):
                        print(f'Framing review {cam.name} {label}: {rect}')
        for label,target in targets:
            screen = bounds([target])
            for ob,rect,inv,eye,leaf in projected[cam]:
                if label==ob.name or not overlap(screen,rect):
                    continue
                ray = inv @ target-eye
                if ob.ray_cast(eye,ray.normalized(),distance=ray.length)[0]:
                    reason = 'canopy' if leaf else ob.name
                    warnings.setdefault((cam.name,f'{label} behind {reason}'),set()).add(scene.frame_current)
                    break
        margin = .025
        if (cam==hero and not 65<=scene.frame_current<=112) or (cam in fixed and scene.frame_current==1):
            for label,points in protected:
                rect = bounds(points)
                if not rect or not all(margin<=a and b<=1-margin for a,b in rect):
                    if cam==hero:
                        flag(label+' clipped')
                    else:
                        print(f'Framing review {cam.name} {label}: {rect}')
        aerial = cam.name=='Cam_Top' or (cam==hero and scene.frame_current>=185)
        focus = []
        if cam.name=='Cam_Ocean' or (cam==hero and scene.frame_current<=64):
            focus = [p for ob in procession for p in corners(ob.name)]
        elif cam==hero and scene.frame_current<=112:
            focus = doorway
            for target in door_samples:
                ray = target-cam.location
                hit,_,_,_,blocker,_ = scene.ray_cast(deps,cam.location,ray.normalized(),distance=ray.length-.28)
                if hit:
                    flag(f'door behind {blocker.name}')
        elif cam.name=='Cam_Back' or (cam==hero and scene.frame_current<=184):
            focus = rear_subjects
        if focus and not all(margin<=a and b<=1-margin for a,b in bounds(focus)):
            raise ValueError(f'Subject clipped in {cam.name} at {scene.frame_current}: {bounds(focus)}')
        courier = bounds(rider)
        if courier and all(b>=0 and a<=1 for a,b in courier) and not all(margin<=a and b<=1-margin for a,b in courier):
            raise ValueError(f'Rider clipped in {cam.name} at {scene.frame_current}: {courier}')
        silhouettes = [('Sky-Gate',bounds(gate)),('rider',courier)]
        for i,points in enumerate(balloons):
            rect = bounds(points)
            inside = rect and all(margin<=a and b<=1-margin for a,b in rect)
            outside = not rect or any(b<-margin or a>1+margin for a,b in rect)
            if not inside and (aerial or not outside):
                raise ValueError(f'Balloon {i} lacks margin in {cam.name} at {scene.frame_current}')
            for label,silhouette in silhouettes:
                if overlap(rect,silhouette):
                    raise ValueError(f'Balloon {i} overlaps {label} in {cam.name} at {scene.frame_current}')
            silhouettes.append((f'balloon {i}',rect))
        if cam.name in ('Cam_Grand','Cam_Ocean') or (cam==hero and scene.frame_current<=112):
            door = bounds(doorway)
            silhouettes.append(('door',door))
            if overlap(courier,door):
                flag('rider / door')
        if cam.name=='Cam_Back' or (cam==hero and 113<=scene.frame_current<=184):
            for i,name in enumerate(('Feathered spray','Feathered spray.001')):
                impact = bounds(corners(name))
                silhouettes.append((f'impact {i}',impact))
                if overlap(courier,impact):
                    flag(f'rider / impact {i}')
        # A projected box may graze another without visible occlusion. Report
        # these near passes separately from mandatory editorial clearances.
        for i,points in enumerate(wings):
            rect = bounds(points)
            if rect and all(b>=0 and a<=1 for a,b in rect) and not all(margin<=a and b<=1-margin for a,b in rect):
                flag(f'wing {i} margin')
            for label,other in silhouettes:
                if overlap(rect,other):
                    flag(f'wing {i} / {label}')
            silhouettes.append((f'wing {i}',rect))
    for frame in range(1,241):
        scene.frame_set(frame)
        rider = corners('Rowan • courier of the grove')+corners('Courier scarf')
        wings = [[ob.matrix_world @ v.co for v in ob.data.vertices] for ob in planes]
        for cam in fixed+[hero]:
            check(cam,rider,wings)
    for (camera,label),frames in warnings.items():
        print(f'Projection review {camera} {label}: {len(frames)} frames, first {min(frames)}')
    scene.frame_set(1)


def build():
    configure()
    palette()
    ocean()
    islands()
    square()
    mill()
    village()
    great_oak()
    festival()
    cameras()


def previews():
    scene.cycles.samples = 64
    hero = scene.camera
    scene.cycles.adaptive_threshold = .035
    labels = ('Grand','Ocean','Back','Top')
    for label in labels:
        scene.camera = bpy.data.objects['Cam_'+label]
        scene.render.filepath = str(ROOT/'renders'/('preview_'+label.lower()+'.png'))
        bpy.ops.render.render(write_still=True)
    scene.camera = hero


if __name__ == '__main__':
    build()
    (ROOT/'renders').mkdir(exist_ok=True)
    scene.render.filepath = '//renders/hero_'
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'magical_treehouse_village.blend'))
    previews()
