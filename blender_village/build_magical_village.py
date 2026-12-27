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
        source = coords.outputs['Object']
        if name in ('Chestnut','Smoke darkened beams'):
            grain = node(tree,'Attribute',-1450,300)
            grain.attribute_name = 'grain'
            source = grain.outputs['Vector']
        if name in ('Furrowed oak','Chestnut','Smoke darkened beams') or name.startswith('Basalt'):
            stretch = node(tree,'VectorMath',-1160,320)
            stretch.operation = 'MULTIPLY'
            stretch.inputs[1].default_value = ((1.25,1.25,.095) if name=='Furrowed oak'
                                               else (.8,.8,3) if name.startswith('Basalt') else (.055,1,1))
            tree.links.new(source,stretch.inputs[0])
            source = stretch.outputs[0]
            noise.inputs['Distortion'].default_value = .38
        if name=='Glacial lace':
            flow = node(tree,'VectorMath',-1190,-140)
            flow.operation = 'ADD'
            flow.inputs[1].driver_add('default_value',2).driver.expression = 'frame*.27'
            tree.links.new(source,flow.inputs[0])
            source = flow.outputs[0]
        tree.links.new(source, noise.inputs['Vector'])
        mix = node(tree, 'Mix', -680, 320)
        mix.data_type = 'RGBA'
        for i, k in [(6, .25), (7, 1.65)]:
            mix.inputs[i].default_value = (*(c*k for c in color), 1)
        relief = noise.outputs[0]
        if name=='Furrowed oak':
            fissures = node(tree,'ValToRGB',-835,-120)
            dark,lit = fissures.color_ramp.elements
            dark.position,lit.position = .39,.53
            tree.links.new(relief,fissures.inputs[0])
            relief = fissures.outputs[0]
        tree.links.new(relief, mix.inputs[0])
        tree.links.new(mix.outputs[2], p['Base Color'])
        bump = node(tree, 'Bump', -630, -80)
        bump.inputs['Distance'].default_value = depth
        tree.links.new(relief, bump.inputs['Height'])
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
    global clays, panes, violet, cream, teal, foam, falls, light, iron, paving, flowers
    oak = material('Furrowed oak', (.19,.068,.026), texture=(4,.18))
    wood = material('Chestnut', (.31,.105,.037), texture=(7,.04))
    trim = material('Smoke darkened beams', (.09,.031,.015), texture=(5,.025))
    red = material('Vermilion lacquer', (.68,.043,.014), .32)
    tile = material('Fired clay', (.57,.1,.032), texture=(9,.018))
    gold = material('Gilt edge', (.98,.49,.072), .29)
    gold.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .46
    plaster = material('Honey limewash', (.87,.54,.26), texture=(6,.02))
    glass = material('Hearth windows', (1,.32,.038), .23, glow=3.6)
    panes = [glass,material('Amber panes',(.92,.21,.025),.19,glow=1.8),
             material('Sky reflection',(.065,.23,.28),.11,glow=.28)]
    violet = [material('Wisteria',c,leaf=True) for c in ((.39,.12,.67),(.83,.48,.98))]
    clays = [tile,material('Sienna',(.38,.054,.018)),material('Sun baked clay',(.76,.205,.066))]
    light = material('Fire silk', (1,.45,.08), glow=16)
    rock = [material('Basalt %d'%i, c, texture=(2,.23)) for i,c in enumerate(
        [(.14,.105,.09),(.25,.17,.115),(.095,.085,.09),(.32,.24,.17)])]
    paving = material('Sandstone', (.57,.42,.28), texture=(5,.04))
    grass = material('Velvet meadow', (.23,.42,.045), texture=(3,.07))
    leaves = [material('Oak leaf %d'%i, c, leaf=True) for i,c in enumerate(
        [(.014,.155,.063),(.055,.32,.067),(.19,.47,.052),(.48,.69,.095)])]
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
    if mat in (wood,trim):
        axes = [a,b,c]
        k = max(range(3),key=lambda i:size[i])
        length,y,z = axes[k:]+axes[:k]
        bevel = min(.028,y.length*.28,z.length*.28)
        by,bz = 1-bevel/y.length,1-bevel/z.length
        rows = []
        for sign in (-1,1):
            row = []
            for j,l in [(-by,-1),(by,-1),(1,-bz),(1,bz),(by,1),(-by,1),(-1,bz),(-1,-bz)]:
                grain_coords[len(verts)+len(rows)*8+len(row)] = (sign*length.length,j*y.length+V(p).x,l*z.length+V(p).z)
                row.append(V(p)+sign*length+j*y+l*z)
            rows.append(row)
        loft(rows,mat)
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
                     (1+grain*sin(i*2.4+j*.49)) for i in range(n)])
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
    loft(rows, mat, not jitter)


def loop(p,r,width,mat,u=X,v=Y):
    tube([V(p)+r*(cos(i*tau/40)*u+sin(i*tau/40)*v) for i in range(41)],width,mat)


def swell(x,y):
    warp = 1.43*sin(.21*x+.16*y)+.78*cos(.37*y-.13*x)
    height = (.118*sin(.42*y+.26*x+warp)+.089*cos(.59*x-.32*y+.84*sin(.44*y))
              +.052*sin(.93*y-.48*x-warp)+.032*sin(1.27*x+.87*y+warp)
              +.021*cos(1.93*y-.83*x+1.3*sin(x*.71)))
    return SEA+height*max(0,min(1,(85-max(abs(x),abs(y)))/16))


def ocean():
    group('01 • Sea and atmosphere')
    water = material('Jade strait', (.008,.26,.235), .105, (.48,.085))
    tree = water.node_tree
    p = tree.nodes['Principled BSDF'].inputs
    p['IOR'].default_value = 1.333
    p['Transmission Weight'].default_value = .24
    p['Coat Weight'].default_value = .045
    fine = node(tree,'TexNoise',-970,-350)
    fine.noise_dimensions = '4D'
    fine.inputs['W'].driver_add('default_value').driver.expression = 'frame * 0.017'
    fine.inputs['Scale'].default_value = 8
    rough = node(tree,'MapRange',-395,520)
    rough.inputs['From Min'].default_value = .28
    rough.inputs['From Max'].default_value = .71
    rough.inputs['To Min'].default_value = .095
    rough.inputs['To Max'].default_value = .34
    tree.links.new(tree.nodes['Noise Texture'].outputs[0],rough.inputs[0])
    tree.links.new(rough.outputs[0],p['Roughness'])
    fine.inputs['Detail'].default_value = 2
    tree.links.new(tree.nodes.get('Texture Coordinate').outputs['Object'], fine.inputs[0])
    bump = node(tree,'Bump',-380,-350)
    bump.inputs['Distance'].default_value = .016
    tree.links.new(fine.outputs[0],bump.inputs['Height'])
    tree.links.new(p['Normal'].links[0].from_socket,bump.inputs['Normal'])
    tree.links.new(bump.outputs[0],p['Normal'])
    depth = node(tree,'TexNoise',-960,620)
    depth.inputs['Scale'].default_value = .067
    tree.links.new(tree.nodes['Texture Coordinate'].outputs['Object'],depth.inputs[0])
    tint = next(n for n in tree.nodes if n.type=='MIX')
    tint.inputs[6].default_value = (.002,.039,.11,1)
    tint.inputs[7].default_value = (.016,.46,.29,1)
    tree.links.new(depth.outputs[0],tint.inputs[0])
    axis = [-800,-240,-110]+[i*.55 for i in range(-140,141)]+[110,240,800]
    n = len(axis)
    for j,y in enumerate(axis):
        for i,x in enumerate(axis):
            k = len(verts)
            verts.append((x,y,swell(x,y)))
            if i and j:
                face((k-n-1,k-n,k,k-1),water,True)
    box((0,0,SEA-4),(1600,1600,.2),teal)
    flush('Ripples • 1600 m')
    world = scene.world = bpy.data.worlds.new('Apricot morning')
    t = world.node_tree
    sky = node(t,'TexSky',-500,0)
    sky.sky_type = 'SINGLE_SCATTERING'
    sky.sun_elevation = radians(11)
    sky.sun_rotation = radians(19)
    sky.sun_size = radians(2.1)
    sky.aerosol_density = .72
    sky.sun_intensity = .16
    sky.location.x = -790
    horizon = node(t,'VectorMath',-480,0)
    horizon.operation = 'ADD'
    horizon.inputs[1].default_value = (.58,.99,1.64)
    t.links.new(sky.outputs[0],horizon.inputs[0])
    t.links.new(horizon.outputs[0],t.nodes['Background'].inputs[0])
    t.nodes['Background'].inputs['Strength'].default_value = .21
    cloud = material('Apricot cumulus',(.98,.87,.76),texture=(.21,.38))
    for i in range(13):
        a = i*tau/13
        p = radial(a)*245+Z*rand(15,37)
        for j in range(-5,6):
            r = (6-abs(j))*rand(1.35,2.8)+2
            q = p+radial(a+pi/2)*j*6+Z*r*.42
            oval(q,(r+4,r+2,r*.68),cloud,18)
            for k in range(3):
                b = q+radial(rand(0,tau))*r*.72+Z*r*rand(.03,1.02)
                oval(b,(r*.72,r*.65,r*rand(.42,.78)),cloud,16)
    flush('High cumulus banks').visible_shadow = False
    fill = bpy.data.lights.new('Lagoon bounce','AREA')
    fill.energy,fill.size,fill.color = 4200,18,(.63,.84,1)
    place('Canopy fill',fill,(0,-17,6)).rotation_euler = V((0,17,6)).to_track_quat('-Z','Y').to_euler()
    haze = bpy.data.materials.new('Far mist')
    t = haze.node_tree
    t.nodes.remove(t.nodes.get('Principled BSDF'))
    vol = node(t,'VolumeScatter',-200,0)
    vol.inputs['Density'].default_value = .009
    t.links.new(vol.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    for side in (-1,1):
        box((0,side*205,-6),(830,154,32),haze)
        box((side*205,0,-6),(154,256,32),haze)
    flush('Distant haze banks')
    sun = bpy.data.lights.new('Honey rim','SUN')
    sun.energy, sun.angle, sun.color = 3.8, radians(3.4), (1,.74,.46)
    place('Western sunlight',sun).rotation_euler = V((1,.92,-.78)).to_track_quat('-Z','Y').to_euler()


def froth(p,r):
    for j in range(26):
        a = rand(0,tau)
        q = p+radial(a)*r*rand(.78,1.25)+Y*rand(0,r*.74)
        path = []
        for i in range(6):
            b = q+radial(a+1.57)*i*.11+Y*(i*i*.015)+X*rand(-.055,.055)
            b.z = swell(b.x,b.y)+.042
            path.append(b)
        tube(path,[.009,.038,.072,.047,.024,.005],foam if j%3 else falls,4)


def crag(p,r,h):
    n = 76
    rim = [1+.045*sin(i*tau/n*7)+rand(-.032,.032) for i in range(n)]
    rows = []
    for j,(z,s) in enumerate([(-.78,.36),(-.76,.54),(-.66,.71),(-.61,.59),(-.55,.74),
                              (-.36,.87),(-.31,.83),(-.29,.94),(-.1,1),(-.04,1),(0,.97)]):
        rows.append([p+radial(i*tau/n)*r*s*rim[i]*(1-(.24*max(0,cos(i*tau/n*5+.8))**3 if j in (3,5,6) else 0))+Z*h*(z+(rand(-.035,.035) if j<9 else 0))
                     for i in range(n)])
    loft(rows,lambda j,i: grass if j==9 else rock[[2,0,1,2,0,1,2,1,0][j]])
    for i in range(17):
        a = i*2.4
        d = radial(a)
        s = r*rand(.09,.21)
        q = p+d*r*rand(.54,.77)-Z*h*rand(.39,.71)
        lateral = Z.cross(d)
        rows = [[q+Z*s*z+(lateral*cos(k*tau/8)*1.55+d*sin(-k*tau/8))*s*w*rand(.91,1.1)
                 for k in range(8)] for z,w in [(-.57,.73),(-.42,1),(.13,1.07),(.36,.81)]]
        loft(rows,rng.choice(rock))
        for j in range(3):
            b = q+lateral*s*rand(-1,1)+d*s*.94-Z*s*.28
            oval(b,(s*.24,s*.31,s*.2),rng.choice(rock),6,.23)
    for i in range(int(6*r)):
        a = i*tau/int(6*r)
        q = p+radial(a)*r*rim[int(a*n/tau)]*.95
        s = r*rand(.04,.105)
        oval(q-Z*s*1.49,(s,s,s*1.45),rng.choice(rock),7,.19)
        oval(q-Z*.17,(s,s,.36),grass,7,.18)
        for j in range(4):
            b = q+radial(a+rand(-.6,.6))*s*.87
            length = rand(.8,4.5)
            tube([b,b-Z*.55,b-Z*length], [.12,.084,.008],rng.choice(leaves[:2]),5)
            if j==0:
                for k in range(12):
                    oval(b-Z*length*k/12+X*.12*(-1)**k,(.19,.13,.24),rng.choice(leaves[:3]),5)
        if i%3==0:
            b = q-Z*h*.39-radial(a)*r*.072
            c = b-Z*h*rand(.22,.53)-radial(a+.31)*r*.22
            tube([q-Z*.24,q+radial(a)*s-Z*s,b,c,c-Z*1.26],[.51,.43,.31,.13,.012],oak,11,.17)
            tube([b,b+radial(a+1.7)*.9-Z*1.2,c+X*1.3],[.24,.14,.014],oak)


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
        if -71<q.y<-24 and -22<q.x<24:
            q.x += 26 if q.x>=0 else -26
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
    mist = bpy.data.materials.new('Plunge spray')
    t = mist.node_tree
    t.nodes.remove(t.nodes['Principled BSDF'])
    scatter = node(t,'VolumeScatter',-220,0)
    spray = node(t,'TexNoise',-760,40)
    spray.noise_dimensions = '4D'
    spray.inputs['Scale'].default_value = 1.25
    spray.inputs['Detail'].default_value = 2
    spray.inputs['W'].driver_add('default_value').driver.expression = 'frame*.048'
    t.links.new(node(t,'TexCoord',-980,40).outputs['Object'],spray.inputs['Vector'])
    density = node(t,'MapRange',-510,40)
    density.inputs['From Min'].default_value = .42
    density.inputs['From Max'].default_value = .72
    density.inputs['To Max'].default_value = .48
    t.links.new(spray.outputs[0],density.inputs[0])
    t.links.new(density.outputs[0],scatter.inputs['Density'])
    t.links.new(scatter.outputs[0],t.nodes['Material Output'].inputs['Volume'])
    for x,width,reach in [(-5,1.52,5.5),(5,.87,3.6)]:
        for j in range(18):
            u = (j-8.5)/9
            phase = j*.91+x
            speed = reach+rand(-.52,.52)
            gravity = rand(12,17)
            radius = width*rand(.052,.108)
            def stream(t):
                drop = gravity*t*t
                twist = t*(phase+3)
                return V((x+width*u*(1+.34*t)+.56*t*t+.29*t*sin(twist),
                          13.45+speed*t+.28*t*cos(twist),.16-drop))
            duration = sqrt(14.65/gravity)
            path = [stream(duration*i/24) for i in range(25)]
            rod(V((x+width*u,10,.14)),path[0],width*.071,falls,5)
            count = rng.randint(11,19) if j%4==1 else 25
            tube(path[:count],[radius*(1-.56*i/count)*rand(.8,1.18) for i in range(count)],
                 foam if j%5==0 else falls,6)
            for k in range(16):
                t0 = rand(.28,1) if count==25 else rand((count-1)/24,1)
                q = stream(duration*t0)+radial(rand(0,tau))*rand(.03,.79)*t0
                r = rand(.019,.063)
                oval(q,(r,r,r*rand(1.6,4.1)),foam,4)
        end = V((x+.56,13.45+reach,SEA))
        for j in range(210):
            a = j*2.4
            b = end+radial(a)*rand(.1,1.8)*width
            b.y += rand(-.65,1.28)
            b.z = swell(b.x,b.y)+rand(.04,1.02)**4
            r = rand(.06,.28)
            oval(b,(r,r*.84,r*rand(.52,1.65)),foam,5,.24)
            if j%7==0:
                tube([b+radial(a)*i*.21+Z*sin(pi*i/5)*r*3 for i in range(6)],
                     [.084,.075,.05,.037,.021,.008],foam,5)
        froth(end,width*1.71)
        oval(end+Z*.56,(2.3*width,1.98,1.57*width),mist,14)
    cascade = flush('Twin bridal falls')
    cascade.shape_key_add(name='Basis')
    ripple = cascade.shape_key_add(name='Wind across the falls')
    for point in ripple.data:
        x,y,z = point.co
        t = max(0,-z/14)
        point.co += V((.19*sin(4*x+z),.1*cos(3*y+z),.21*sin(x*3+y*4)))*t
    ripple.driver_add('value').driver.expression = '.5+.5*sin(frame*.24)'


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
    clay = rng.choice(clays)
    for i in range(7):
        box(at((i-3)*.49,0,.17),(.48*s,2.82*s,rand(.34,.56)*s),rng.choice(rock),u,v)
    for x in (-1.6,1.6):
        rod(at(x,-1.48,1.37),at(x*.53,-1.48,2.03),.079*s,wood)
        oval(at(x,-1.54,1.52),(.06*s,)*3,gold)
    for x in (-.82,.82):
        box(at(x,-1.64,.49),(1.19*s,.41*s,.32*s),wood,u,v)
        for i in range(10):
            q = at(x+rand(-.51,.51),-1.64,rand(.68,.89))
            oval(q,(.129*s,)*3,leaves[1],5)
            oval(q+Z*.1*s,(.086*s,)*3,rng.choice(flowers),5)
    if rng.random()<.56:
        box(at(1.23,.74,3.04),(.46*s,.51*s,1.38*s),rock[0],u,v)
        box(at(1.23,.74,3.7),(.59*s,.61*s,.18*s),clay,u,v)
    box(at(0,0,1.05),(3.45*s,2.64*s,2.1*s),plaster,u,v)
    for side in (-1,1):
        loft([[at(x,side*y,z) for x,z in [(-1.73,2.08),(1.73,2.08),(0,3.34)]]
              for y in (1.31,1.34)],wood)
        for x in (-1.67,0,1.67):
            box(at(x,side*1.34,1.05),(.13*s,.14*s,2.14*s),trim,u,v)
        for x in (-.82,.82):
            box(at(x,side*1.326,1.2),(.94*s,.035*s,1.16*s),rng.choice(panes[:2]),u,v)
            for dx in (-.23,.23):
                for sign in (-1,1):
                    rod(at(x+dx-.21,side*1.43,.98),at(x+dx+.21,side*1.43,.98+sign*.33),.018*s,iron)
                    rod(at(x+dx-.21,side*1.43,.98+sign*.33),at(x+dx+.21,side*1.43,.98),.018*s,iron)
            for dx in (-.49,0,.49):
                box(at(x+dx,side*1.425,1.2),(.085*s,.21*s,1.26*s),wood,u,v)
            for h in (.59,1.36,1.81):
                box(at(x,side*1.425,h),(1.14*s,.23*s,.077*s),trim,u,v)
        box(at(1.74*side,0,1.22),(.06*s,1.12*s,1.05*s),rng.choice(panes),u,v)
        for z in (.15,1.98):
            box(at(0,0,z),(3.58*s,2.84*s,.16*s),trim,u,v)
        slope = (u-Z*.71*side).normalized()
        normal = slope.cross(v)
        for k in range(8):
            x = (k+.5)*.27
            for j in range(12):
                b = at(side*x,(j-5.5+.44*(k%2))*.305,3.49-x*.71+rand(-.015,.015))
                m = clay if rng.random()<.69 else rng.choice(clays)
                box(b,(.385*s,.301*s,.091*s),m,slope,v,normal)
                rod(b+normal*.049*s-slope*.175*s,b+normal*.049*s+slope*.175*s,.041*s,m,5)
            oval(at(side*x,-1.86,3.36-x*.71),(.09*s,)*3,wood,6)
        for y in (-1.84,1.84):
            tube([at(side*t,y,3.32-.71*t+.11*sin(t*3)) for t in (0,.52,1,1.51,1.96,2.24)],
                 [.11,.14,.11,.17,.15,.063],wood)
            rod(at(0,y,3.49),at(side*2.24,y,1.9),.103*s,trim)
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
        lip = [edge(i)[0] for i in range(-24,25)]
        tube([b-Z*.18 for b in lip],.154,red)
        tube([b-Z*.31 for b in lip],.052,gold)
        tube(lip,.128,gold)
        for b in lip[::4]:
            rod(b-Z*.2,b-Z*.46-Y*side*.53,.086,red)
            oval(b-Z*.18+Y*side*.14,(.083,)*3,gold)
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
    flush('Plaza paving')
    for i in range(3):
        box(p+Z*(.1+.2*i),(7.4-i*.48,5.4-i*.4,.2),paving)
    box(p+Z*1.99,(5,2.96,2.8),red)
    for side in (-1,1):
        for i in range(-5,6):
            box(p+X*i*.43+Y*side*1.5+Z*1.92,(.34,.08,1.97),glass)
        for i in (-3,-1,1,3):
            q = p+X*i+Y*side*1.92
            rod(q+Z*.55,q+Z*3.5,.173,red,16)
            for j in range(3):
                box(q+Z*(2.94+j*.165),(.54+j*.37,.48+j*.25,.14),gold if j==1 else red)
            for h in (.7,3,3.28):
                rod(q+Z*h,q+Z*(h+.15),.225,gold)
        for h in (1.02,2.31,2.84,3.29):
            box(p+Y*side*1.62+Z*h,(6.3,.17,.115),trim)
        oval(p+X*side*2.55-Y*2.18+Z*2.54,(.29,.29,.45),red)
    pagoda_roof(p+Z*3.44,4,2.85,1.36,teal)
    box(p+Z*4.57,(4.8,1.96,1.42),red)
    pagoda_roof(p+Z*5.18,3.34,1.93,1.48,iron)
    for i in range(-5,6):
        box(p+X*i*.39-Y*1.02+Z*4.99,(.26,.1,.47),gold)
    hall = flush('大雄宝殿 • gilded double eaves')
    hall.scale = (1.19,)*3
    hall.location = -.19*p-X*.55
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
    for name,pos,energy in [('Hall lanterns',(-6.5,-7.6,2.65),420),('Cedar lantern',(0,-4.45,2.22),175)]:
        lamp = bpy.data.lights.new(name,'POINT')
        lamp.energy,lamp.color,lamp.shadow_soft_size = energy,(1,.42,.11),.81
        place(name,lamp,pos)
    lamp = bpy.data.lights.new('Bonfire','POINT')
    lamp.energy,lamp.color,lamp.shadow_soft_size = 780,(1,.27,.045),.65
    place('Firelight',lamp,p+Z*.94)
    seat = V((6.42,-6.6,.89))
    bough = seat+Z*4.25
    tube([Z*3.32,V((3,-3,4.6)),bough-X,bough+X*1.2],[.52,.38,.21,.095],oak,12,.16)
    for side in (-1,1):
        rod(seat+X*side*.79,bough+X*side*.79,.038,cream)
    box(seat,(1.84,.6,.16),wood)
    flush('Story circle')


def mill():
    p = V((10.7,-4.8,0))
    tube([p,p+Z*1.1,p+Z*6.2],[1.82,1.68,1.14],cream,24)
    for h,r in ((.22,1.84),(3.38,1.58),(6.19,1.36)):
        loop(p+Z*h,r,.14,wood)
    tube([p+Z*6.21,p+Z*8.26],[1.66,.07],tile,24)
    for i in range(9):
        d = radial(i*tau/9)
        box(p+d*1.59+Z*2.2,(.47,.13,1),glass,radial(i*tau/9-pi/2),d)
    q = p+Z*5.84-Y*1.94
    rod(q+Y*2,q-Y*.33,.28,wood)
    flush('Flour mill')
    hub = q
    q = V((0,0,0))
    oval(q,(.4,.4,.4),gold)
    thread = material('Linen cord',(1,.94,.73))
    for i in range(4):
        a = i*pi/2+.52
        d,t = X*cos(a)+Z*sin(a),Z*cos(a)-X*sin(a)
        rod(q,q+d*4.54,.091,wood)
        for j in range(10):
            b = d*(1.17+j*.37)
            w = .56+j*.065
            rod(b-Y*.025,b+t*w-Y*.025,.037,wood)
        for j in range(10):
            b = d*(1.17+j*.37)
            w = .56+j*.065
            for k in range(6):
                verts.append(b+t*w*k/5-Y*(.18*sin(pi*k/5)*sin(pi*j/9)))
                if j and k:
                    n = len(verts)
                    face((n-8,n-2,n-1,n-7),cream,True)
        for j in range(24):
            b = d*(1.17+j*.136)+t*(.49+j*.024)-Y*.059
            rod(b,b+d*.079+t*.028,.021,thread,5)
        rod(d*1.17+t*.56,d*4.5+t*1.145,.06,wood)
    rotor = flush('Four linen sails')
    rotor.location = hub
    rotor.driver_add('rotation_euler',1).driver.expression = 'frame * 0.024'


nests = [(-1.04,7.9,6.3,.89),(.057,8.6,9,1),(.94,8.4,6.6,1.08),
         (2.17,7.8,8.7,.91),(3.2,8.5,6.8,1), (4.06,8,9.4,.84)]


def village():
    group('04 • Bough houses and northern galleries')
    platforms = []
    for i,(a,r,h,s) in enumerate(nests):
        p = radial(a)*r+Z*h
        cottage(p,a,s)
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
    # Lobed sprays share folded leaf geometry.
    for j in range(1020):
        a = rand(0,tau)
        h = rand(-1,1)
        r = sqrt(1-h*h)*(1+.24*sin(3*a+h)+.13*cos(5*a-2*h)+.17*cos(a))
        p = (radial(a)*r+Z*h)*rand(.58,1.03)
        u = radial(a+rand(-1,1))
        v = Z.cross(u)*rand(.024,.057)
        d = (u+Z*rand(-.85,.73))*rand(.083,.166)
        k = len(verts)
        verts.extend((p-d,p-v,p+d,p+v,p+Z*.036))
        m = leaves[min(3,max(0,tone+int(h*1.21)+rng.choice([-1,0,0,0,1])))]
        face((k,k+1,k+4,k+3),m)
        face((k+1,k+2,k+3,k+4),m)
    obj = flush('Spray')
    data = obj.data
    bpy.data.objects.remove(obj,do_unlink=True)
    return data


def limb(points,widths,n=14):
    path,radii = [],[]
    for i,(a,b) in enumerate(zip(points,points[1:])):
        start = (b-points[max(0,i-1)])*.5
        end = (points[min(len(points)-1,i+2)]-a)*.5
        for j in range(4):
            t = j/4
            path.append(a.lerp(b,t*t*(3-2*t))+t*(1-t)*((1-t)*start-t*end))
            radii.append(widths[i]*(1-t)+widths[i+1]*t)
    tube(path+[points[-1]],radii+widths[-1:],oak,n,.13)


def great_oak():
    group('05 • The Great Oak')
    sprays = [crown_mesh(i) for i in (1,2)]
    def tuft(p,r,tone):
        ob = place('Sun leaves',sprays[tone],p)
        ob.scale = (r,r*rand(.75,1.04),r*rand(.53,.91))
        ob.rotation_euler = (rand(-.22,.22),rand(-.22,.22),rand(0,tau))
    spine = [V(p) for p in [(0,0,-.4),(0,0,1.4),(-.5,.2,3.5),(.2,.54,6),
                             (.72,0,8),(-.3,0,11),(-.64,.7,14),(.4,0,17),(0,0,21)]]
    limb(spine,[3.32,2.66,2.12,1.82,1.56,1.35,1.09,.79,.21],56)
    for i in range(19):
        a = i*tau/19
        d = radial(a)
        if d.y<-.81:
            continue
        foot = radial(a+.22)*4.1+Z*.29
        limb([spine[2]+d*1.43,d*2.65+Z*1.07,foot,d*rand(5,6.4)-Z*.14],
             [.72,.91,.51,.085])
        limb([d*2.65+Z*1.07,foot+radial(a+1.4)*.52,radial(a+.43)*5.54],[.53,.29,.028])
    for a,r,h,s in nests:
        d = radial(a)
        limb([Z*(h-4),d*3+Z*(h-3.3),radial(a+.12)*5.7+Z*(h-1.78),
              d*r+Z*(h-.59),d*(r+2)+Z*(h-.38)],[.93,.79,.63,.41,.12])
    for i in range(24):
        a = i*tau/24
        path = [p+radial(a+.21*j+.17*sin(j*1.47+i*.28))*r
                for j,(p,r) in enumerate(zip(spine,[3.19,2.58,2.09,1.79,1.51,1.29,1.05,.73]))]
        limb(path,[.43,.37,.31,.25,.23,.17,.13,.038],9)
    # Fans along the gaps between the six balconies, with a high off-centre leader.
    for i,(x,y,h,r) in enumerate([(-14,7,16,3.2),(-10,6,19,3.8),(-4,12,16,2.55),
            (1,13,14,3.1),(11,7,18,3.4),(14,8,20,2.7),(5,6,22,2.85),
            (1,3,25,3.55),(-3,1,21,3.25),(-2,-4,16,2.25),(-12,-7,15,2.6),
            (11,-5,16,2.45),(-5,4,24,2.65)]):
        tip = V((x,y,h))
        d = V((x,y,0)).normalized()
        side = Z.cross(d)
        base = Z*min(19,h-6.4)
        b = base.lerp(tip,.64)+side*1.15-Z*.91
        limb([base,base.lerp(b,.48)-side*1.52-Z*.67,b,tip-d*1.3-Z*1.56,tip],
             [.92,.71,.48,.32,.1],17)
        tuft(tip,r,0)
        for j in range(5):
            q = tip+side*rand(-r,r)+d*rand(-1,1.4)+Z*rand(-1.65,2.45)
            if j==0:
                q = b+side*1.93+Z*1.96
            if any((q.xy-(radial(a)*radius).xy).length<2.85 for a,radius,_,_ in nests):
                q += d*2.1
            fork = b.lerp(q,.56)-Z*.62+side*.61
            limb([b,fork,q],[.31,.17,.038],10)
            tuft(q,r*rand(.48,.74),int(q.z>h))
            spur = fork+side*(-1)**j*1.23+Z*rand(.66,1.64)
            limb([fork,spur-Z*.55,spur],[.14,.08,.021],8)
            tuft(spur,r*rand(.23,.38),i%2)
        if i in (0,3,5,10,11):
            for j in range(18):
                q = tip+side*rand(-1.67,1.67)+d*rand(.6,1.8)
                length = rand(2.3,5.2)
                rod(q,q-Z*length,.028,leaves[0])
                for k in range(10):
                    t = k/10
                    w = .19-.13*t
                    oval(q-Z*(length*(.48+.52*t))+X*.09*sin(k),(w,w,.22),violet[k%2],5,.17)
    flush('Twisted bole and scaffold limbs')
    p = V((0,-3.32,1.43))
    for sign in (-1,1):
        limb([V((-.38,-1.32,4.9)),p+X*sign*.84+Z*1.53+Y*.66,
              p+X*sign*1.66+Z*.46,p+X*sign*1.83-Z*.81-Y*.24,
              p+X*sign*2.45-Y*1.62-Z*1.36],[.57,.54,.39,.51,.055])
        for j in range(3):
            box((sign*(1.39-j*.24),-3.61-j*.42,.15),(.54,.41,.24),paving)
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
    for i in range(2):
        box((0,-3.87-i*.54,.22-i*.092),(2.48+i*.31,.66,.18),paving)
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


def regatta():
    for i in range(5):
        scale = 1.38 if i==0 else .87
        p = V((0,0,0))
        oval(p,(.44,.26,.24),cream if not i else gold)
        oval(p+X*.29+Z*.29,(.19,)*3,teal if not i else gold)
        oval(p+X*.49+Z*.26,(.14,.105,.054),tile)
        for side in (-1,1):
            oval(p+X*.38+Y*.148*side+Z*.34,(.034,)*3,iron)
            oval(p-X*.08+Y*.2*side,(.26,.093,.146),wood)
        duck = flush('Pond procession')
        duck.scale = (scale,)*3
        duck.location = (13-i*1.61,-64+.83*sin(i*2),SEA+.12)
        wake(duck,.34)
    box((0,0,-.14),(3.5,.91,.16),wood)
    for j in range(5):
        for side in (-1,1):
            path = [V((i*.48,side*(1-(i/5)**2)*(.56+j*.093),j*.15+.28*(i/5)**4-.23))
                    for i in range(-5,6)]
            tube(path,.105,wood if j<4 else trim)
    for x in (-1,0,1):
        box((x,0,.23),(.39,1.42,.13),wood)
    for side in (-1,1):
        rod(X*.4,X*(-1.4)+Y*side*2.33,.071,trim)
        box((-1.4,side*2.33,0),(.63,.28,.09),wood)
    box((.85,0,.56),(.38,.38,.52),glass)
    boat = flush('Lantern skiff')
    boat.scale = (1.37,)*3
    boat.location = (-10,-58,SEA+.09)
    wake(boat,1.3)


def wake(ob,w):
    for side in (-1,1):
        for j in range(2):
            tube([V((-w*(1+i*.46),side*w*(1+i*.21+j*.26),.0)) for i in range(11)],
                 [.042*(1-i/11) for i in range(11)],foam,4)
    trail = flush('Feathered wake')
    start,y = ob.location.xy
    for frame in range(1,242,4):
        x = start+(frame-1)*.035
        z = swell(x,y)
        ob.location.z = z+.12
        trail.location = (x,y,z+.046)
        for obj in (ob,trail):
            obj.location.x = x
            obj.keyframe_insert(data_path='location',frame=frame)


def flight():
    for i in range(4):
        if i:
            for sign in (-1,1):
                k = len(verts)
                verts.extend([(1,0,0),(-.69,.89*sign,.15),(-.61,.08*sign,0),(-.61,0,-.36)])
                face((k,k+1,k+2),cream)
                face((k,k+2,k+3),gold)
            ob = flush('Folded glider')
        else:
            rod(-X*1.68,X*1.65,.072,wood)
            tube([-X*2.46,-X*1.21],[.38,.09],gold,12,.19)
            tube([Z*.04,Z*.93+X*.26],[.46,.24],teal,12)
            oval(X*.33+Z*1.24,(.31,.29,.34),plaster)
            oval(X*.29+Z*1.48,(.52,.48,.077),red)
            tube([X*.3+Z*1.49,-X*.09+Z*2.1],[.33,.025],red)
            tube([X*.13+Z*.99,-X*.85+Z*.72,-X*1.85+Z*1.02],[.145,.14,.045],red)
            for sign in (-1,1):
                d = Y*sign
                tube([d*.21+Z*.8,d*.37+X*.54+Z*.51,X*.93],[.13,.1,.074],teal)
                tube([d*.23+Z*.17,d*.39+X*.43-Z*.26,d*.38-Z*.89],[.17,.13,.096],trim)
            ob = flush('Rowan • courier of the grove')
        previous = None
        route = [(9,-13,13),(14,-10,12),(18,-3,14),(15,4,16),(10,1,18),
                 (6,-2,19),(3,-7,15),(-6,-11,12),(-16,-6,10),(-18,6,14),
                 (-11,14,12),(-3,19,8),(6,20,6),(14,15,11),(19,7,14),(21,-3,17)]
        for j,point in enumerate(route):
            frame = min(240,1+j*16)
            if i:
                a = -.98+(frame-1)*tau/240+i*.94
                ob.location = radial(a)*(17+i*1.7+3.8*sin(3*a+i))+Z*(13-i+3*sin(a*2+i))
                rot = V((-sin(a),cos(a),.23*cos(2*a+i))).to_track_quat('X','Z').to_euler()
            else:
                ob.location = point
                direction = V(route[min(j+1,15)])-V(route[max(j-1,0)])
                rot = direction.to_track_quat('X','Z').to_euler()
            rot.x += .32*sin(j*1.27+i)
            if previous is not None:
                rot.make_compatible(previous)
            ob.rotation_euler = previous = rot
            ob.keyframe_insert(data_path='location',frame=frame)
            ob.keyframe_insert(data_path='rotation_euler',frame=frame)


def festival():
    group('06 • Balloon regatta')
    regatta()
    flight()
    for i,(x,y,z,r) in enumerate([(-43,9,23,2.94),(28,-1,20,2.61),(41,5,22,2.02)]):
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
    clusters = [((-17,-6,3),4),((-10,-11,7),2),((13,-9,5),3),
                ((16,4,10),2),((7,18,4),4),((-12,12,9),3)]
    lanterns = [V(center)+V((rand(-1.81,1.81),rand(-1.6,1.6),j*1.29+rand(-.4,.4)))
                for center,count in clusters for j in range(count)]
    for i,p in enumerate(lanterns):
        tube([p,p+Z*.16,p+Z*.56,p+Z*.72],[.174,.261,.26,.21],glass,12)
        loop(p,.18,.031,red)
        loop(p+Z*.72,.21,.028,gold)
        oval(p+Z*.045,(.13,.13,.095),light)
        rod(p-Z*.38,p,.034,red)
        ob = flush('Wishing lantern %02d'%i)
        ob.scale = (1.32,)*3
        ob.location = -.32*p
        ob.keyframe_insert(data_path='location',frame=1)
        ob.location += V((rand(.54,1.45),.36,rand(1.8,3.7)))
        ob.keyframe_insert(data_path='location',frame=240)


def cameras():
    group('07 • Cinema')
    def shot(name,pos,target,lens):
        data = bpy.data.cameras.new(name)
        data.lens,data.clip_end = lens,2000
        ob = place(name,data,pos)
        ob.rotation_euler = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
        return ob
    shot('Cam_Grand',(30,-84,26),(0,0,8),30)
    shot('Cam_Ocean',(-2,-118,-11),(3,0,4.5),34)
    shot('Cam_Back',(-25,92,14),(0,0,5),26)
    shot('Cam_Top',(5,-39,91),(0,0,6),42)
    hero = shot('Hero Flythrough',(0,-90,7),(0,0,6),32)
    previous = None
    door = ((.34,-12.3,2.57),(0,-3.31,1.64))
    falls_view = ((-13,73,10),(0,8,1))
    aerial = ((-8,29,99),(0,0,6))
    for frame,pos,target in [(1,(-2,-118,-11),(3,0,4.5)),(35,(3,-68,2),(0,0,5)),
                             (57,(1,-28,4),(0,-3,3)),(72,*door),(83,*door),
                             (99,(9,-32,7),(0,-3,5)),(119,(47,-28,12),(0,0,6)),
                             (139,(69,16,-6),(0,0,5)),(158,(39,67,7),(0,4,2)),
                             (176,*falls_view),(188,*falls_view),(209,(-32,62,55),(-2,1,5)),
                             (230,*aerial),(240,*aerial)]:
        hero.location = pos
        rot = (V(target)-V(pos)).to_track_quat('-Z','Y').to_euler()
        if previous is not None:
            rot.make_compatible(previous)
        previous = rot
        hero.rotation_euler = rot
        hero.keyframe_insert(data_path='location',frame=frame)
        hero.keyframe_insert(data_path='rotation_euler',frame=frame)
    scene.camera = hero
    # Check projected bounds on the actual interpolated camera, including the basket.
    from bpy_extras.object_utils import world_to_camera_view
    balloon = bpy.data.objects['Silk aerostat 0']
    scene.frame_set(1)
    corners = [balloon.matrix_world @ V(c) for c in balloon.bound_box]
    gate = [V((x,y,z)) for x in (-31,-23) for y in (-5.5,-2.5) for z in (1,6.7)]
    def bounds(points):
        projected = [world_to_camera_view(scene,hero,p) for p in points]
        return [(min(p[i] for p in projected),max(p[i] for p in projected)) for i in (0,1)]
    for frame in range(1,241):
        scene.frame_set(frame)
        if all(max(a,c,0)<=min(b,d,1) for (a,b),(c,d) in zip(bounds(corners),bounds(gate))):
            raise ValueError(f'Sky-Gate overlap at frame {frame}')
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
