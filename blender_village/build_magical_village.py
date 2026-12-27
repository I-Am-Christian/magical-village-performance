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
    scene.cycles.adaptive_threshold = .045
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = 1280, 544
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -1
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
    if glow:
        p['Emission Color'].default_value = m.diffuse_color
        p['Emission Strength'].default_value = glow
    if texture:
        scale, depth = texture
        noise = node(tree, 'TexNoise', -1000, 150)
        noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = 5
        coords = node(tree, 'TexCoord', -1250, 100)
        tree.links.new(coords.outputs['Object'], noise.inputs['Vector'])
        mix = node(tree, 'Mix', -680, 320)
        mix.data_type = 'RGBA'
        for i, k in [(6, .25), (7, 1.65)]:
            mix.inputs[i].default_value = (*(c*k for c in color), 1)
        tree.links.new(noise.outputs[0], mix.inputs[0])
        tree.links.new(mix.outputs[2], p['Base Color'])
        bump = node(tree, 'Bump', -630, -80)
        bump.inputs['Distance'].default_value = depth
        tree.links.new(noise.outputs[0], bump.inputs['Height'])
        tree.links.new(bump.outputs[0], p['Normal'])
    if leaf:
        trans = node(tree, 'BsdfTranslucent', 140, -280)
        trans.inputs[0].default_value = (*color, 1)
        mix = node(tree, 'MixShader', 380, 200)
        mix.inputs[0].default_value = .32
        tree.links.new(shader.outputs[0], mix.inputs[1])
        tree.links.new(trans.outputs[0], mix.inputs[2])
        out = tree.nodes.get('Material Output')
        out.location.x = 610
        tree.links.new(mix.outputs[0], out.inputs[0])
    return m


def palette():
    global oak, wood, trim, red, tile, gold, plaster, glass, rock, grass, leaves
    global cream, teal, foam, falls, light, iron, paving, flowers
    oak = material('Furrowed oak', (.19,.068,.026), texture=(4,.18))
    wood = material('Chestnut', (.31,.105,.037), texture=(7,.04))
    trim = material('Smoke darkened beams', (.09,.031,.015))
    red = material('Vermilion lacquer', (.68,.043,.014), .32)
    tile = material('Fired clay', (.57,.1,.032), texture=(9,.018))
    gold = material('Gilt edge', (.98,.49,.072), .29)
    gold.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .46
    plaster = material('Honey limewash', (.87,.54,.26), texture=(6,.02))
    glass = material('Hearth windows', (1,.32,.038), glow=7)
    light = material('Fire silk', (1,.45,.08), glow=16)
    rock = [material('Basalt %d'%i, c, texture=(2,.23)) for i,c in enumerate(
        [(.14,.105,.09),(.25,.17,.115),(.095,.085,.09),(.32,.24,.17)])]
    paving = material('Sandstone', (.57,.42,.28), texture=(5,.04))
    grass = material('Velvet meadow', (.23,.42,.045), texture=(3,.07))
    leaves = [material('Oak leaf %d'%i, c, leaf=True) for i,c in enumerate(
        [(.09,.26,.021),(.22,.43,.026),(.41,.61,.045),(.58,.71,.09)])]
    cream = material('Canvas', (.99,.84,.52))
    teal = material('Peacock enamel', (.012,.29,.31), .34)
    foam = material('Sea froth', (.64,1,.93), glow=.42)
    falls = material('Glacial lace', (.22,.8,.83), .22, (5,.03), .26)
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


def flush(name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for m in slots:
        mesh.materials.append(m)
    mesh.polygons.foreach_set('material_index', indices)
    mesh.polygons.foreach_set('use_smooth', smooth)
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
    loft([[V(p)+h-a-b,V(p)+h+a-b,V(p)+h+a+b,V(p)+h-a+b] for h in (-c,c)], mat)


def tube(points, widths, mat, n=8, grain=0):
    pts = list(map(V,points))
    rows = []
    u = None
    for j,p in enumerate(pts):
        d = (pts[min(j+1,len(pts)-1)]-pts[max(j-1,0)]).normalized()
        if u is None:
            u = d.orthogonal()
        v = d.cross(u).normalized()
        u = v.cross(d)
        r = widths[j] if isinstance(widths,list) else widths
        rows.append([p+(u*cos(i*tau/n)+v*sin(i*tau/n))*r*
                     (1+grain*sin(i*2.4+j*.49)) for i in range(n)])
    loft(rows, mat, True)


def rod(a,b,r,m,n=8):
    tube([a,b], r, m, n)


def oval(p, scale, mat, n=9, jitter=0):
    a,b,c = scale
    rows = []
    for t in (-1.49,-.86,-.31,.31,.86,1.49):
        rows.append([V(p)+V((a*cos(i*tau/n)*cos(t),b*sin(i*tau/n)*cos(t),c*sin(t)))*
                     (1+rand(-jitter,jitter)) for i in range(n)])
    loft(rows, mat, not jitter)


def loop(p,r,width,mat,u=X,v=Y):
    tube([V(p)+r*(cos(i*tau/40)*u+sin(i*tau/40)*v) for i in range(41)],width,mat)


def ocean():
    group('01 • Sea and atmosphere')
    water = material('Jade strait', (.008,.235,.24), .15, (.64,.13))
    tree = water.node_tree
    p = tree.nodes['Principled BSDF'].inputs
    p['IOR'].default_value = 1.333
    p['Transmission Weight'].default_value = .24
    p['Coat Weight'].default_value = .18
    fine = node(tree,'TexNoise',-970,-350)
    fine.inputs['Scale'].default_value = 5
    fine.inputs['Detail'].default_value = 2
    tree.links.new(tree.nodes.get('Texture Coordinate').outputs['Object'], fine.inputs[0])
    bump = node(tree,'Bump',-380,-350)
    bump.inputs['Distance'].default_value = .016
    tree.links.new(fine.outputs[0],bump.inputs['Height'])
    tree.links.new(p['Normal'].links[0].from_socket,bump.inputs['Normal'])
    tree.links.new(bump.outputs[0],p['Normal'])
    verts.extend([(x,y,SEA) for x,y in [(-800,-800),(800,-800),(800,800),(-800,800)]])
    face((0,1,2,3),water)
    box((0,0,SEA-4),(1600,1600,.2),teal)
    flush('Ripples • 1600 m')
    world = scene.world = bpy.data.worlds.new('Apricot morning')
    t = world.node_tree
    sky = node(t,'TexSky',-500,0)
    sky.sky_type = 'SINGLE_SCATTERING'
    sky.sun_elevation = radians(11)
    sky.sun_rotation = radians(19)
    sky.sun_size = radians(2.1)
    sky.aerosol_density = 1.3
    sky.sun_intensity = .42
    sky.location.x = -790
    horizon = node(t,'VectorMath',-480,0)
    horizon.operation = 'ADD'
    horizon.inputs[1].default_value = (1.05,1.55,1.82)
    t.links.new(sky.outputs[0],horizon.inputs[0])
    t.links.new(horizon.outputs[0],t.nodes['Background'].inputs[0])
    t.nodes['Background'].inputs['Strength'].default_value = .21
    haze = bpy.data.materials.new('Far mist')
    t = haze.node_tree
    t.nodes.remove(t.nodes.get('Principled BSDF'))
    vol = node(t,'VolumeScatter',-200,0)
    vol.inputs['Density'].default_value = .009
    t.links.new(vol.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    for side in (-1,1):
        box((0,side*205,-6),(830,154,32),haze)
    flush('Distant haze banks')
    sun = bpy.data.lights.new('Honey rim','SUN')
    sun.energy, sun.angle, sun.color = 4.3, radians(7), (1,.74,.46)
    place('Western sunlight',sun).rotation_euler = V((1,.92,-.78)).to_track_quat('-Z','Y').to_euler()


def froth(p,r):
    for k in range(3):
        for j in range(8):
            a = j*tau/8+rand(0,.28)
            tube([p+radial(a+i*.054)*(r+k*.46+rand(-.07,.07)) for i in range(9)],
                 [.012,.044,.065,.08,.06,.055,.04,.03,.009],foam if k==0 else falls,5)


def crag(p,r,h):
    n = 76
    rim = [1+.045*sin(i*tau/n*7)+rand(-.032,.032) for i in range(n)]
    rows = []
    for j,(z,s) in enumerate([(-1,.09),(-.87,.36),(-.66,.63),(-.61,.59),(-.55,.74),
                              (-.36,.87),(-.31,.83),(-.29,.94),(-.1,1),(-.04,1),(0,.97)]):
        rows.append([p+radial(i*tau/n)*r*s*rim[i]+Z*h*(z+(rand(-.035,.035) if j<9 else 0))
                     for i in range(n)])
    loft(rows,lambda j,i: grass if j==9 else rock[[2,0,1,2,0,1,2,1,0][j]])
    for i in range(int(6*r)):
        a = i*tau/int(6*r)
        q = p+radial(a)*r*rim[int(a*n/tau)]*.95
        s = r*rand(.04,.105)
        oval(q-Z*s*1.49,(s,s,s*1.45),rng.choice(rock),7,.19)
        oval(q-Z*.17,(s,s,.36),grass,7,.18)
        for j in range(4):
            b = q+radial(a+rand(-.6,.6))*s*.87
            tube([b,b-Z*.55,b-Z*rand(.8,3.8)], [.15,.105,.008],rng.choice(leaves[:2]),5)
        if i%3==0:
            tube([q-Z*s,q-Z*3,q-Z*5-X*.48,q-Z*rand(6,8)], [.22,.16,.084,.012],oak)


def islands():
    group('02 • Hanging gardens')
    crag(V((0,0,0)),14,11)
    crag(V((-27,-4,1)),4.6,6)
    for side in (-1,1):
        for k in range(3):
            c = V((side*(8.5+k*.32),5.6,.24+k*.45))
            r = 3.45-k*.63
            rod(c-Z*.3,c+Z*.18,r,rock[1],26)
            rod(c+Z*.18,c+Z*.29,r+.04,grass,26)
    flush('Strata, rootlets and moss')
    for i in range(34):
        q = radial(i*tau/34)*rand(21,63)+Z*(SEA+.04)
        r = rand(.7,3.4)
        oval(q-Z*.35,(r,r,r*.79),rng.choice(rock),8,.23)
        oval(q+Z*r*.51,(r*.74,r*.75,r*.18),grass,8,.15)
        froth(q,r*1.14)
    flush('Tidal skerries')
    for i in range(85):
        a = i*tau/85
        p = radial(a)*rand(280,370)+Z*SEA
        r = rand(19,48)
        oval(p-Z*2,(r,r*.8,rand(4,15)),iron,16,.13)
    flush('Distant headlands')
    for x in (-5,5):
        p = V((x,11,.06))
        for i in range(27):
            q = p+X*rand(-.94,.94)
            end = q+Y*rand(5.8,7.4)+Z*SEA
            tube([q,q+Y*2.5,q+Y*3.16-Z*.36,q+Y*4-Z*1.7,
                  q+Y*5-Z*5,end],[.11,.14,.12,.1,.085,.13],foam if i%4==0 else falls,6)
            oval(end+Z*rand(0,.6),(.45,.54,rand(.4,1.1)),foam)
        froth(p+Y*6.6+Z*SEA,1.7)
    flush('Twin bridal falls')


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
    box(p-Z*.16,(w,d,.32),wood,u,v)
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
            rod(b-Z*.15,p-Z*1.9+v*edge*.5,.14,trim)
            for j in range(5):
                c = b-u*side*.38*j
                rod(c,c+Z*.79,.043,trim)
            rod(b+Z*.79,b+Z*.79-u*side*1.52,.066,wood)


def cottage(p,a,s=1):
    v,u = -radial(a),radial(a+pi/2)
    deck(p,u,v,5*s,4.1*s)
    def at(x,y,h):
        return p+s*(u*x+v*y+Z*h)
    box(at(0,0,1.05),(3.45*s,2.64*s,2.1*s),plaster,u,v)
    for side in (-1,1):
        loft([[at(x,side*y,z) for x,z in [(-1.73,2.08),(1.73,2.08),(0,3.34)]]
              for y in (1.31,1.34)],wood)
        for x in (-1.67,0,1.67):
            box(at(x,side*1.34,1.05),(.13*s,.14*s,2.14*s),trim,u,v)
        for x in (-.82,.82):
            box(at(x,side*1.35,1.2),(.94*s,.12*s,1.16*s),glass,u,v)
            for dx in (-.49,0,.49):
                box(at(x+dx,side*1.43,1.2),(.062*s,.08*s,1.26*s),wood,u,v)
            for h in (.59,1.36,1.81):
                box(at(x,side*1.43,h),(1.14*s,.1*s,.077*s),trim,u,v)
        box(at(1.74*side,0,1.22),(.06*s,1.12*s,1.05*s),glass,u,v)
        for z in (.15,1.98):
            box(at(0,0,z),(3.58*s,2.84*s,.16*s),trim,u,v)
        slope = (u-Z*.71*side).normalized()
        normal = slope.cross(v)
        for k in range(7):
            b = at(side*(k+.5)*.31,0,3.48-(k+.5)*.22)
            box(b,(.43*s,3.6*s,.14*s),tile,slope,v,normal)
        for k in range(17):
            y = (k-8)*.22
            rod(at(0,y,3.57),at(side*2.17,y,2.03),.056*s,tile,6)
        rod(at(0,side*1.8,3.52),at(side*2.21,side*1.8,1.96),.1*s,trim)
        oval(at(1.96*side,-1.6,1.67),(.14*s,.14*s,.24*s),glass)
    rod(at(0,-1.93,3.55),at(0,1.93,3.55),.13*s,tile)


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
            tube(a,.044,mat)
        tube([edge(i)[0] for i in range(-24,25)],.108,gold)
        for i in (-24,24):
            a,b,c = edge(i)
            k = len(verts)
            verts.extend([a,b,c,p+X*(i/24)*w*.87+Z*h*.24])
            face((k,k+1,k+2,k+3),mat)
            tube(edge(i),.11,gold)
            q = edge(i)[0]
            tube([q,q+X*i*.013+Z*.13,q+X*i*.02+Z*.56],[.14,.1,.01],gold)
    tube([edge(i)[2] for i in range(-24,25)],.145,gold)


def square():
    group('03 • Hall of the Great Hero and cedar causeway')
    for i in range(-12,13):
        for j in range(-7,8):
            x,y = i*.76+(j%2)*.38,j*.61-6
            if (x/9.2)**2+((y+6)/4.6)**2<1:
                box((x,y,.045),(.74,.59,.095),paving)
    p = V((-6,-4.7,.1))
    for i in range(3):
        box(p+Z*(.1+.2*i),(7.4-i*.48,5.4-i*.4,.2),paving)
    box(p+Z*1.99,(5,2.96,2.8),red)
    for side in (-1,1):
        for i in range(-5,6):
            box(p+X*i*.43+Y*side*1.5+Z*1.92,(.34,.08,1.97),glass)
        for i in (-3,-1,1,3):
            q = p+X*i+Y*side*1.92
            rod(q+Z*.55,q+Z*3.5,.173,red,16)
            for h in (.7,3,3.28):
                rod(q+Z*h,q+Z*(h+.15),.225,gold)
        for h in (1.02,2.31,2.84,3.29):
            box(p+Y*side*1.62+Z*h,(6.3,.17,.115),trim)
        oval(p+X*side*2.55-Y*2.18+Z*2.54,(.29,.29,.45),red)
    pagoda_roof(p+Z*3.44,4,2.85,1.36,teal)
    box(p+Z*4.57,(4.8,1.96,1.42),red)
    pagoda_roof(p+Z*5.18,3.34,1.93,1.48,iron)
    flush('大雄宝殿 • gilded double eaves')
    p = V((-27,-4,1))
    for side in (-1,1):
        q = p+X*side*1.67
        rod(q,q+Z*4.84,.24,red,16)
        rod(q,q+Z*.8,.32,iron)
        oval(q+Z*3.09-X*side*.54,(.25,.25,.4),glass)
    box(p+Z*3.68,(5.36,.35,.28),red)
    box(p+Z*4.36,(5.98,.54,.37),red)
    pagoda_roof(p+Z*4.55,3.36,1,.63,teal)
    bridge(p+X*3.9+Z*.1,V((-12.3,-4,.1)),-1.55,2,red)
    flush('Cloud gate and vermilion arch')
    p = V((3.7,-7,.1))
    for j in range(16):
        oval(p+radial(j*tau/16)+Z*.18,(.26,.25,.22),rock[j%4],7,.12)
    for i in range(9):
        d = radial(i*tau/9)
        rod(p+d*.81+Z*.11,p-d*.26+Z*.55,.114,trim)
        tube([p+d*.38+Z*.2,p+d*.24+Z*.6,p+d*.28+Z*rand(.76,1.58)],
             [.2,.15,.005],light if i%2 else glass)
    lamp = bpy.data.lights.new('Bonfire','POINT')
    lamp.energy,lamp.color,lamp.shadow_soft_size = 240,(1,.23,.035),.65
    place('Firelight',lamp,p+Z*.94)
    flush('Story circle')


def mill():
    p = V((10.7,-4.8,0))
    tube([p,p+Z*1.1,p+Z*6.2],[1.82,1.68,1.14],cream,24)
    for h,r in ((.22,1.84),(3.38,1.58),(6.19,1.36)):
        loop(p+Z*h,r,.14,wood)
    tube([p+Z*6.21,p+Z*8.26],[1.66,.07],tile,24)
    for i in range(9):
        d = radial(i*tau/9)
        box(p+d*1.48+Z*2.2,(.47,.13,1),glass,radial(i*tau/9-pi/2),d)
    q = p+Z*5.84-Y*1.94
    rod(q+Y*2,q-Y*.33,.28,wood)
    for i in range(4):
        a = i*pi/2+.52
        d,t = X*cos(a)+Z*sin(a),Z*cos(a)-X*sin(a)
        rod(q,q+d*4.54,.091,wood)
        for j in range(9):
            b = q+d*(1.17+j*.37)
            w = .56+j*.065
            box(b+t*w/2,(.359,w,.049),cream,d,t,-Y)
            rod(b+d*.18,b+d*.18+t*(w+.08),.033,wood)
    flush('Flour mill • four linen sails')


def village():
    group('04 • Bough houses and northern galleries')
    platforms = []
    for i in range(6):
        a = i*tau/6-.99
        p = radial(a)*8+Z*[6.3,9,6.6,8.7,6.8,9.4][i]
        cottage(p,a)
        platforms.append(p)
        if i in (1,4):
            q = p+Z*3.98-radial(a)*.81
            for sign in (-1,1):
                for offset in (-1.68,.71):
                    b = p+radial(a+pi/2)*sign*2.29+radial(a)*offset
                    rod(b,b+Z*3.47,.135,trim)
                    rod(b+Z*3.47,b+Z*3.74-radial(a+pi/2)*sign*.56,.14,trim)
            cottage(q,a,.79)
        flush('Bough nest %02d'%i)
    for i,p in enumerate(platforms):
        q = platforms[(i+1)%6]
        d = (q-p).normalized()
        d.z = 0
        d.normalize()
        bridge(p+d*2.86,q-d*2.86,.56,1.01,wood)
    flush('Suspended walks')
    for i,(x,y,z) in enumerate([(-9,13,-2),(0,16,-3.4),(9,13,-2),(0,15,.18)]):
        p = V((x,y,z))
        a = pi/2-x*.052
        cottage(p,a,.86)
        for side in (-1,1):
            b = p+radial(a+pi/2)*side*1.76
            rod(b,b-radial(a)*4-Z*3,.18,wood)
        if i == 3:
            for dx in (-2,2):
                rod(p+X*dx,p+X*dx-Z*3.58,.13,trim)
        flush('Northern lodge %02d'%i)
    for side in (-1,1):
        bridge(V((side*2,16.9,-3.4)),V((side*7.7,14.9,-2)),.64,1,wood)
    flush('Falls crossings')


def crown_mesh(tone):
    # Folded leaves on nested ellipsoids, shared by many separate sprays.
    for j in range(1850):
        a = rand(0,tau)
        h = rand(-1,1)
        r = sqrt(1-h*h)
        p = (radial(a)*r+Z*h)*rand(.58,1.03)
        u = radial(a+rand(-1,1))
        v = Z.cross(u)*rand(.024,.057)
        d = (u+Z*rand(-.85,.73))*rand(.07,.137)
        k = len(verts)
        verts.extend((p-d,p-v,p+d,p+v,p+Z*.036))
        m = leaves[min(3,max(0,tone+int(h*1.6)+rng.choice([-1,0,0,0,1])))]
        face((k,k+1,k+4,k+3),m)
        face((k+1,k+2,k+3,k+4),m)
    obj = flush('Spray')
    data = obj.data
    bpy.data.objects.remove(obj,do_unlink=True)
    return data


def great_oak():
    group('05 • The Great Oak')
    sprays = [crown_mesh(i) for i in (1,2)]
    def tuft(p,r,tone):
        ob = place('Sun leaves',sprays[tone],p)
        ob.scale = (r,r*rand(.75,1.04),r*rand(.44,.72))
        ob.rotation_euler = (rand(-.22,.22),rand(-.22,.22),rand(0,tau))
    spine = [V(p) for p in [(0,0,-.4),(0,0,1.4),(-.5,.2,3.5),(.2,.54,6),
                             (.72,0,8),(-.3,0,11),(-.64,.7,14),(.4,0,17),(0,0,21)]]
    tube(spine,[3.45,2.83,2.46,2.3,1.96,1.67,1.32,.86,.24],oak,56,.125)
    for i in range(19):
        a = i*tau/19
        d = radial(a)
        if d.y<-.81:
            continue
        tube([spine[2]+d*1.7,d*2.65+Z*1.07,radial(a+.11)*4.1+Z*.26,d*rand(5,6.4)-Z*.14],
             [.66,.72,.41,.065],oak,13,.15)
    for i in range(6):
        a = i*tau/6-.99
        d = radial(a)
        h = [6.3,9,6.6,8.7,6.8,9.4][i]
        tube([Z*(h-4),d*3+Z*(h-3.3),radial(a+.12)*5.7+Z*(h-1.78),
              d*8+Z*(h-.59),d*10+Z*(h-.38)],[1.15,.98,.69,.47,.12],oak,16,.13)
    for i in range(17):
        a = i*2.4
        d = radial(a)
        r = (14.3-i*.64)*rand(.87,1.12)
        h = 16+i*.45+rand(-.7,.7)
        if abs(cos(a-.057))>.78:
            h = max(h,19.8)
        b = d*r*.67+Z*(h-2.3)
        tip = radial(a+.19)*r+Z*h
        tube([Z*(h-6.1),radial(a-.16)*r*.38+Z*(h-3.1),b,
              d*r*.91+Z*(h-1.4),tip],[.93,.72,.5,.31,.09],oak,13,.14)
        for j in range(4):
            q = b+radial(a+rand(-1.45,1.45))*rand(2.1,5)+Z*rand(1.6,3.98)
            tube([b,b.lerp(q,.57)-Z*.43,q],[.37,.22,.045],oak,9,.12)
            tuft(q,rand(2.45,3.89),int(j%2))
            tuft(q+radial(rand(0,tau))*1.82+Z*.48,rand(1.6,2.39),1)
        tuft(tip,3.42,0)
    tuft(V((-1,-1,23.3)),3.71,1)
    flush('Twisted bole and scaffold limbs')
    p = V((0,-3.52,1.43))
    rod(p+Y*1.58,p,1.56,oak,48)
    rod(p,p-Y*.11,1.29,glass,48)
    for j in range(-6,7):
        h = sqrt(1.14**2-(j*.171)**2)
        box(p-Y*.16+X*j*.171,(.157,.118,h*2),wood)
    loop(p-Y*.14,1.37,.145,trim,X,Z)
    loop(p-Y*.23,1.16,.044,gold,X,Z)
    oval(p+X*.69-Y*.29,(.115,.103,.115),gold)
    rod(p+Z*.46-Y*.22,p+Z*.46-Y*.26,.302,glass,32)
    loop(p+Z*.46-Y*.27,.312,.048,trim,X,Z)
    box((0,-4.04,.17),(2.17,.84,.21),paving)
    flush('The round cedar door')
    for i in range(340):
        p = radial(rand(0,tau))*rand(10.9,13.55)
        if (p-V((10.7,-4.8,0))).length<2 or (p.x<-10 and abs(p.y+4)<1.4) or (p.y>10 and abs(abs(p.x)-5)<1.3):
            continue
        r = rand(.23,.84)
        tuft(p+Z*r*.2,r,0)
        for j in range(3):
            oval(p+radial(j*2)*r*.4+Z*r*.73,(.083,.082,.09),rng.choice(flowers),5)
    flush('Rim wildflowers')


def festival():
    group('06 • Balloon regatta')
    for i,(x,y,z,r) in enumerate([(-34,6,16,3.39),(25,7,20,3.04),(34,3,12,2.25)]):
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
    for i in range(18):
        p = radial(i*2.4)*rand(15.6,21)+Z*rand(2.8,12)
        tube([p,p+Z*.16,p+Z*.56,p+Z*.72],[.174,.261,.26,.21],glass,12)
        loop(p,.18,.031,red)
        loop(p+Z*.72,.21,.028,gold)
        oval(p+Z*.045,(.13,.13,.095),light)
        ob = flush('Wishing lantern %02d'%i)
        ob.keyframe_insert(data_path='location',frame=1)
        ob.location = (rand(.54,1.45),.36,rand(1.8,3.7))
        ob.keyframe_insert(data_path='location',frame=240)


def cameras():
    group('07 • Cinema')
    def shot(name,pos,target,lens):
        data = bpy.data.cameras.new(name)
        data.lens,data.clip_end = lens,2000
        ob = place(name,data,pos)
        ob.rotation_euler = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
        return ob
    shot('Cam_Grand',(30,-84,26),(0,0,7),31)
    shot('Cam_Ocean',(-2,-118,-11),(3,0,4.5),34)
    shot('Cam_Back',(-25,92,14),(0,0,3),28)
    shot('Cam_Top',(3,-31,91),(0,0,5),32)
    hero = shot('Hero Flythrough',(0,-90,7),(0,0,6),32)
    for frame,pos,target in [(1,(29,-87,21),(0,0,6)),(80,(8,-65,14),(0,0,6)),
                             (160,(-25,-46,10),(-2,0,7)),(240,(-42,-24,13),(-2,0,7))]:
        hero.location = pos
        hero.rotation_euler = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
        hero.keyframe_insert(data_path='location',frame=frame)
        hero.keyframe_insert(data_path='rotation_euler',frame=frame)
    scene.camera = hero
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
    hero = scene.camera
    for label in ('Grand','Ocean','Back','Top'):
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
