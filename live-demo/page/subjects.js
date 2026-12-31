// What the app looks for, one entry per invitation code. To change the subject, change only this file.
// items: found by the camera. asks: questions a camera can't answer. All points add up to 100.
// Only the tree has a 3D practice yard; its items also say where to stand and what to point at:
//   at: where to stand (x, z) · look: points to film, in order · tag: where the label is pinned
const SUBJECTS = {
  OAK482: {
    thing: 'tree', practice: true,
    guides: 'a homeowner who is filming a tree so that a tree company can prepare a quote',
    safety: 'never send them near wires, under loose branches, onto a roof, ladder or road',
    hello: 'Hi! Stand back and show me the whole tree.',
    texts: {
      'card-title': 'Follow the orange dot', 'card-text': 'Point your phone at the dot and hold still while the ring fills.',
      'home-line': "Dave's Tree Service wants to see the oak in your backyard.", 'home-film': 'Film the tree',
      'home-end': 'Dave visits and sets the price', 'home-end-small': 'He arrives already knowing the job',
      'safe-line': 'Never go near wires or under loose branches. Stop before you film, and lower the phone when you walk.',
      sub: 'Details collected, out of 100. The price comes after he visits.',
    },
    views: { welcome: 'welcome', home: 'home', guide0: 'guide0', guide1: 'guide1', guide2: 'guide2', ask: 'ask', result: 'result' },
    items: [
      { id: 'size', name: 'Tree size', icon: 'tree', hint: 'whole tree, rough height', points: 15, at: [2, 25], fov: 60, look: [[0, 1, 0], [0.2, 14.4, 0]], tag: [5.4, 14.6, 3],
        walk: "Stand back until you see the whole tree.", say: "Start at the roots and tilt up slowly.", found: "Got it. About 50 feet tall.", label: 'About 50 ft', note: 'About 50 ft tall. Dave confirms on site' },
      { id: 'wires', name: 'Wires', icon: 'wire', hint: 'any wires near the tree', points: 15, at: [3.4, 21], fov: 55, look: [[8, 9, 12], [8, 8.6, 1]], tag: [8.3, 9.6, 3],
        walk: "Stay right here. Look up to the right.", say: "Follow the wires with your phone. Don't go closer.", found: "I see wires close to the branches.", label: 'Wires close by', note: 'Wires close to the branches, right side' },
      { id: 'under', name: 'Around it', icon: 'house', hint: 'what is under or around it: house, fence, pool', points: 15, at: [-1.5, 23], fov: 60, look: [[4, 0.8, 4], [-6.4, 3.6, -2]], tag: [-6, 7.4, -3],
        walk: "Take a few steps to your left.", say: "Now sweep across everything under the branches.", found: "The roof is partly under the tree.", label: 'Roof underneath', note: 'House roof is partly under the branches' },
      { id: 'trunk', name: 'Trunk', icon: 'trunk', hint: 'trunk and base: rot, holes, dead wood', points: 20, half: true, at: [1, 15], fov: 24, look: [[0.1, 0.5, 0.8], [0.12, 2.1, 0.8]], tag: [0.6, 3.3, 0.9],
        walk: "Stop here. I'll zoom in for you.", say: "Hold still on the trunk.", found: "There's a dark hole. Dave will check it.", label: 'Hole in trunk', note: "Hole seen. A camera can't tell how deep" },
      { id: 'gate', name: 'Gate', icon: 'gate', hint: 'the gate or way in, rough width', points: 10, at: [6.4, 9.6], fov: 46, look: [[15, -1.1, 7.3], [15, -0.9, 7.3]], tag: [15, 1.1, 7.3],
        walk: "Phone down, and walk toward the gate.", say: "Show me the whole gate, side to side.", found: "About 4 and a half feet wide.", label: 'About 4.5 ft wide', note: 'Gate about 4.5 ft wide. Dave measures it' },
      { id: 'path', name: 'Way out', icon: 'path', hint: 'ground from the tree to the way out, slope', points: 10, at: [1.5, 12.6], fov: 58, look: [[3, 0, 2.2], [10.5, -1.5, 5.4]], tag: [8.6, 0.5, 4.8],
        walk: "Last one. Walk back toward the tree.", say: "Film the ground from the tree to the gate.", found: "The path slopes down to the gate.", label: 'Slopes down', note: 'Grass, sloping down to the gate' },
    ],
    asks: [
      { id: 'stump', name: 'Stump', question: 'What about the stump?', points: 10, icon: 'stump', opts: [['Remove it', 'stump'], ['Leave it', 'tree'], ['Not sure', 'q']] },
      { id: 'wood', name: 'Wood', question: 'And the wood?', points: 5, icon: 'wood', opts: [['Take it away', 'truck'], ['Keep it', 'wood'], ['Not sure', 'q']] },
    ],
  },
  PLANT1: {
    thing: 'plant', practice: false,
    guides: 'an office worker who is filming a potted plant so that a plant company can plan its care and moving',
    safety: 'never ask them to touch cables or sockets, or to climb on furniture',
    hello: 'Hi! Show me the whole plant, from the pot to the top.',
    texts: {
      'card-title': 'Follow the arrow', 'card-text': 'Turn your phone where the orange arrow points, then hold it still for a moment.',
      'home-line': 'Dave wants to see the plant in your office.', 'home-film': 'Film the plant',
      'home-end': 'Dave comes to take care of it', 'home-end-small': 'He arrives already knowing the plant',
      'safe-line': "Don't touch cables or climb on furniture. Stop before you film, and lower the phone when you walk.",
      sub: 'Details collected, out of 100. Dave checks the rest when he comes.',
    },
    views: { welcome: 'welcome', home: 'plant', guide0: 'plant', guide1: 'plantSide', guide2: 'plant', ask: 'plantSide', result: 'plant' },
    items: [
      { id: 'size', name: 'Whole plant', icon: 'tree', points: 15, hint: 'the whole plant from pot to top, rough height' },
      { id: 'wires', name: 'Cables', icon: 'wire', points: 15, hint: 'cables, sockets or a lamp close to the plant' },
      { id: 'under', name: 'Around it', icon: 'house', points: 15, hint: 'what stands beside or above it: desk, wall, shelf, ceiling' },
      { id: 'trunk', name: 'Stem and soil', icon: 'trunk', points: 20, hint: 'base of the stem and the soil close up: rot, mould, dry soil' },
      { id: 'gate', name: 'Leaves', icon: 'leaf', points: 10, hint: 'leaves close up: dry, yellow or damaged' },
      { id: 'path', name: 'Way out', icon: 'path', points: 10, hint: 'the floor and the way to carry it out' },
    ],
    asks: [
      { id: 'water', name: 'Watering', question: 'When was it last watered?', points: 10, icon: 'drop', opts: [['This week', 'drop'], ['Long ago', 'leaf'], ['Not sure', 'q']] },
      { id: 'move', name: 'Moving', question: 'Should it move?', points: 5, icon: 'truck', opts: [['Move it', 'truck'], ['Keep it here', 'house'], ['Not sure', 'q']] },
    ],
  },
};
