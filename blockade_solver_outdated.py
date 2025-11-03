import numpy as np
import pickle
import matplotlib.pyplot as plt
from ortools.sat.python import cp_model

#This solver is outdated, since it doesn't take hint spots into account. Perhaps I'll updte it later.

#generate all possible orientations of the pieces
def flip_and_rotate(piece):
    orientations = []
    rotated=piece
    for side in range(2):
        for flip in range(4):
            rotated = np.rot90(rotated, 1, [1,2])
            temp = rotated[1, :, :].copy()
            rotated[1, :, :] = rotated[2, :, :]
            rotated[2, :, :] = temp
            temp = rotated[4, :, :].copy()
            rotated[4, :, :] = rotated[5, :, :]
            rotated[5, :, :] = temp
            if not any(rotated.shape == existing.shape and np.array_equal(rotated,existing) for existing in orientations):
                orientations.append(rotated.copy())
        for slice in range(3):
            temp = rotated[slice, :, :].copy()
            rotated[slice, :, :] = rotated[slice+3, :, :]
            rotated[slice+3, :, :] = temp
            rotated = np.fliplr(rotated)
    return orientations

# load pieces from a file. they can be rotated and flipped
with open('blockade_pieces.pkl', 'rb') as file:
    pieces = pickle.load(file)
#-------------------------------------------------------------------------------------------------------------------------
#-------------------------------------------------------------USER SECTION------------------------------------------------

#specify whether you want to see all possible solutions or just one
allSols = True
#See the solutions, or just find out how many there are? (only relevant if allSols = True)
displaySols = 1
#Specify whether both sides of board should be displayed on each plot
bothSides = 1

#specify starting piece number (shape), row, and column
#Important: starting pieces should fit properly onto board, but this is not enforced.

starting_pieces = [
    [(flip_and_rotate(pieces[1])[3],0,3)],
]
'''
piece 0 = red
piece 1 = orange
piece 2 = yellow
piece 3 = green
piece 4 = aquamarine
piece 5 = blue
piece 6 = purple
piece 7 = brown
'''

#which columns have obstacles
blocked_cols = [1,5]
concealed_spots = [(0,2),(1,2), (0,4), (1,4)]
concealed_spots=[]

#define board shape
board_rows = 4
board_cols = 8

#-------------------------------------------------------------USER SECTION------------------------------------------------
#-------------------------------------------------------------------------------------------------------------------------
#when all solutions are wanted, this class handles callback
class AllSolutions(cp_model.CpSolverSolutionCallback):
    def __init__(self, placements, vars):
        super().__init__()
        self.vars = vars
        self.placements = placements
        self.num_sols = 0

    def on_solution_callback(self):
        self.num_sols += 1
        if displaySols == True:
            create_sol_grid(self.placements, self.vars, self)

    def get_num_sols(self):
        return self.num_sols

#given the array representing a piece, find what number piece it is
def piecenum(piece):
    for piece_num, original_piece in enumerate(pieces):
        if any(np.array_equal(piece,orientation) for orientation in flip_and_rotate(original_piece)):
            return piece_num+1

#generate all possible placements as a list of [orientation, x, y]
#note that a "placement" on the board does specify an orientation
#also, this function assumes no superfluous rows or columns in a piece array, as well as a rectangular board
def possible_placements(piece):
    placements = []
    blocked = False
    for orientation in flip_and_rotate(piece):
        for row in range(board_rows-orientation.shape[1]+1):
            for col in range(board_cols-orientation.shape[2]+1):
                #search for the column in the piece shape that overlaps a blocked column
                for blocked_col in blocked_cols:
                    for piece_col in range(col,col+orientation.shape[2]):
                        if blocked_col == piece_col:
                            for piece_row in range(orientation.shape[1]):
                                if not (orientation[5,piece_row,piece_col - col]
                                or (not any(orientation[:,piece_row,piece_col - col]))):
                                    blocked = True
                                    break
                if not blocked:
                    placements.append((orientation, row, col))
                blocked = False
    return placements
'''
   def possible_placements(piece):

    placements = []

    blocked = False

    unique_signatures = set()



    for orientation in flip_and_rotate(piece):

        for row in range(board_rows-orientation.shape[1]+1):

            for col in range(board_cols-orientation.shape[2]+1):

                #search for the column in the piece shape that overlaps a blocked column

                for blocked_col in blocked_cols:

                    for piece_col in range(col,col+orientation.shape[2]):

                        if blocked_col == piece_col:

                            for piece_row in range(orientation.shape[1]):

                                if not (orientation[5,piece_row,piece_col - col]

                                or (not any(orientation[:,piece_row,piece_col - col]))):

                                    blocked = True

                                    break

                if not blocked:

                    # Create a signature to detect symmetrical duplicates

                    combined = (orientation[:3] > 0) | (orientation[3:] > 0)

                    signature = (row, col, combined.tobytes())

                    if signature not in unique_signatures:

                        unique_signatures.add(signature)

                        placements.append((orientation, row, col))

                blocked = False

    return placements

'''
#Function that loops through all boolean variables, returning a dictionary linking each grid spot with the variables
# that, if true, would result in that spot being covered. 
def grid_coverage(placements_list, vars_list):
    coverage = {}
    for row in range(board_rows):
        for col in range(board_cols):
            coverage[row,col] = []
    for piece_num, piece_list in enumerate(placements_list):
        for placement_num, (piece, placement_row, placement_col) in enumerate(piece_list):
            for piece_row in range(piece.shape[1]):
                for piece_col in range(piece.shape[2]):
                    if any(piece[:,piece_row,piece_col]):
                        coverage[(placement_row+piece_row,placement_col+piece_col)].append(vars_list[piece_num][placement_num])
    return coverage
    
#given the solution variables and placements, construct an array to represent the solution.
def create_sol_grid(placements_list, vars_list, solver):
    solution_grid = np.zeros((6, board_rows, board_cols))
    for i, piece_placements in enumerate(placements_list):
        for j, (piece, row, col) in enumerate(piece_placements):
            piece_num = piecenum(piece)
            if solver.Value(vars_list[i][j]):
                solution_grid[:, row:row+piece.shape[1], col:col+piece.shape[2]] += piece_num * piece
    #print("Solution grid:")
    #print(solution_grid)
    plot_grid(solution_grid)

#given an array representing the solution, plot it
def plot_grid(solution_grid):
    if bothSides:
        x = 2
    else:
        x=1
    size = 1800
    colors = np.array(["none","red","orange","yellow","xkcd:green","aquamarine","blue","purple","brown"])
    m = ['','$-$','$|$','','$-$','$|$']
    ends = [-0.5,7.5]
    bot = [-3.5,-3.5]
    top = [0.5,0.5]
    plt.plot(ends,bot, color="black", linewidth=2)
    plt.plot(ends,top, color="black", linewidth=2)
    for col in blocked_cols:
        for row in range(solution_grid.shape[1]+2):
            plt.scatter(col, -row+1, s = size*0.8,c="black", marker='$|$')
    for i in range(x):
        for row in range(solution_grid.shape[1]):
                for col in range(solution_grid.shape[2]):
                    for slice in range(int(solution_grid.shape[0]/2)):
                        plt.scatter(col, -row, s = size, marker='s',c=colors[int(solution_grid[slice+3*i,row,col])])
                    for slice in range(int(solution_grid.shape[0]/2)):
                        if not solution_grid[slice+3*i,row,col]:
                            plt.scatter(col, -row, s = size,c="red", alpha=0)
                        else:
                            plt.scatter(col, -row, s = size, marker=m[slice],c="white")
                    if (row,col) in concealed_spots:
                        plt.scatter(col, -row, s = size+40, marker='s',c="white")
                        if col in blocked_cols:
                            plt.scatter(col, -row, s = size*0.8,c="black", marker='$|$')

        if i==1:
            for col in blocked_cols:
                for row in range(solution_grid.shape[1]+2):
                    plt.scatter(col, -row+1, s = size*0.8,c="black", marker='$|$')

        plt.xlim(-0.5, solution_grid.shape[2]-0.5)
        plt.ylim(-solution_grid.shape[1]+1,0)
        plt.gca().set_aspect(1, adjustable='datalim')
        plt.gca().tick_params(left=False, bottom=True, labelleft=False, labelbottom=True)
        plt.show()

#plot starting piece configuration
starting_grid = np.zeros((6, board_rows, board_cols))
for [(starting_piece,row,col)] in starting_pieces:
    piece_num = piecenum(starting_piece)
    starting_grid[:,row:row+starting_piece.shape[1], col:col+starting_piece.shape[2]] += piece_num * starting_piece
plot_grid(starting_grid)

#generate a list of sub-lists, each list corresponds to a different piece. 
#Each sub-list contasins all possible placements for the piece.
placements_list = []
for piece in pieces:
    if not any(
    any(np.array_equal(piece, orient) for orient in flip_and_rotate(starting_piece[0][0]))
    for starting_piece in starting_pieces):
        placements_list.append(possible_placements(piece))
#there's only one possible placement for starting pieces.
for piece_placement in starting_pieces:
    placements_list.append(piece_placement)

Model = cp_model.CpModel()

#create boolean variables: if a certain piece is at a certain placement, it's true. Otherwise, it's false.
#Each boolean variable in the list corresponds directly to the piece and placement at the variable's location in the placement list. 
vars_list = []
for i, piece_list in enumerate(placements_list):
    piece_vars = []
    for j in range(len(piece_list)):
        var = Model.NewBoolVar(f'piece_{i}_placement_{j}')
        piece_vars.append(var)
    vars_list.append(piece_vars)

#constraints:

#exactly one boolean variable can (and must) be true for each piece. Therefore, the sum of all boolean variables for each piece must be 1.
for piece_vars in vars_list:
    Model.add(sum(piece_vars)==1)

#using the grid coverage, enforce that the sum of all boolean variables for each grid location must be 1
coverage = grid_coverage(placements_list, vars_list)
for location in coverage:
    Model.add(sum(coverage[location])==1)

# Solve the model
solver = cp_model.CpSolver()
solution = solver.Solve(Model)

#if there's a solution, plot it.
if solution in (cp_model.OPTIMAL, cp_model.FEASIBLE):
    if allSols:
        solution_printer = AllSolutions(placements_list,vars_list)
        solver.SearchForAllSolutions(Model, solution_printer)
        print("Total number of solutions:")
        print(solution_printer.get_num_sols())
    else:
        create_sol_grid(placements_list, vars_list, solver)
else:
    print("No solution found.")

