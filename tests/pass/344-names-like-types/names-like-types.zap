; A variable may have the same name as a type, also in the first statement of a routine.
struct Node
  byte v
  word w
end
enum Color
  RED, GREEN, BLUE
end

word r[12] @$9C40
word g

proc plain()
  word node
  node = 5                  ; not a declaration
  node += 2
  r[0] = node
end

proc pointer(word ^node)
  node^ = 9
  node^ = node^ + 1
end

proc fields()
  Node node
  node.v = 3
  node.w = 300
  r[2] = node.w + node.v
end

proc array()
  byte node[4]
  node[2] = 6
  r[3] = node[2]
end

func word result(word node)
  node = node * 2
  return node
end

func byte field()
  Node node
  node.v = 8
  return node.v
end

func word two()
  Node first
  Node ^p = @first
  Node node
  byte shade
  shade = Color.BLUE
  first.w = 40
  node.w = 2
  return p^.w + node.w + shade
end

proc main()
  g = 1
  plain()
  pointer(@g)
  r[1] = g
  fields()
  array()
  r[4] = result(21)
  r[5] = field()
  r[6] = two()
end
