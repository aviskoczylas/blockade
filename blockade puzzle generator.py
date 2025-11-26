import numpy as np
import pickle
import matplotlib.pyplot as plt
from ortools.sat.python import cp_model
import random
import os

num_blocked_cols = 1
num_starting_pieces = 0
num_hints = 3
randomize_parameters = True
messages = True
write_to_file = True

puzzle_num = 98  #only matters if writing to file
if os.path.exists(f"sample_puzzles/puzzle{puzzle_num}.png") or os.path.exists(f"sample_solutions/sol{puzzle_num}.png"):
    print("Error - path already exists.")
    assert(False)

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

#define board shape
board_rows = 4
board_cols = 8

class AllSolutions(cp_model.CpSolverSolutionCallback):
    def __init__(self, placements_list, vars_list):
        super().__init__()
        self.vars_list = vars_list
        self.placements_list = placements_list
        self.num_sols = 0
        self.var_footprints = {}
        self.prev_footprints = set()
        
        for piece_num, piece_placements in enumerate(self.placements_list):
            for placement_num, (piece, row, col) in enumerate(piece_placements):
                occupied_spots = []
                for piece_row in range(piece.shape[1]):
                    for piece_col in range(piece.shape[2]):
                        if any(piece[:, piece_row, piece_col]): 
                            occupied_spots.append((row + piece_row, col + piece_col))
                
                self.var_footprints[(piece_num, placement_num)] = frozenset(occupied_spots)

    def on_solution_callback(self): 

        current_solution_footprints = []
        for piece_num, piece_vars in enumerate(self.vars_list):
            for placement_num, var in enumerate(piece_vars):
                if self.Value(var):
                    # Get the footprint for this piece's placement
                    # piecenum is included so swapping two identical pieces is considered distinct
                    footprint = self.var_footprints[(piece_num, placement_num)]
                    current_solution_footprints.append((piece_num, footprint))
                    break #since only one placement can be true anyways
        solution_footprint = frozenset(current_solution_footprints)
        # check if this solution is distinct
        if solution_footprint not in self.prev_footprints:
            self.prev_footprints.add(solution_footprint)
            self.num_sols += 1
            if self.num_sols > 1:
                self.StopSearch()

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
   
#Function that loops through all boolean variables, returning a dictionary linking each grid spot with the variables
# that, if true, would result in that spot being covered. 
def grid_coverage(placements_list, vars_list):
    coverage = {}
    for row in range(board_rows):
        for col in range(board_cols):
            coverage[row,col] = []
    for piece_num, piece_list in enumerate(placements_list): #loop over each piece's list of possible placements
        for placement_num, (piece, placement_row, placement_col) in enumerate(piece_list): #loop over possible placements within the list
            for piece_row in range(piece.shape[1]): #loop over each spot in the piece array.
                for piece_col in range(piece.shape[2]):
                    condition_fulfilled = False
                    if (placement_row+piece_row,placement_col+piece_col) not in hint_spots:
                        condition_fulfilled = any(piece[:,piece_row,piece_col]) #if the piece occupies the spot, this placement will cover this spot
                    else: #for hint spots, we can only add pieces that satisfy the hint condition.
                        hint_condition = hints[(placement_row+piece_row,placement_col+piece_col)]
                        if hint_condition == "solid":
                            condition_fulfilled = piece[0,piece_row,piece_col]
                        elif hint_condition == "horizontal":
                            condition_fulfilled = (piece[1,piece_row,piece_col] and not piece[2,piece_row,piece_col])
                        elif hint_condition == "vertical":
                            condition_fulfilled = (piece[2,piece_row,piece_col] and not piece[1,piece_row,piece_col])
                        elif hint_condition == "both":
                            condition_fulfilled = (piece[1,piece_row,piece_col] and piece[2,piece_row,piece_col])
                    if condition_fulfilled: #since this placement works, add this placement to the appropriate coverage dict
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
    plot_grid(solution_grid, 0)

#given an array representing the solution, plot it
def plot_grid(solution_grid, start):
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
    for row, col in hint_spots:
        plt.scatter(col, -row, s = size, marker='s',c="grey")
        if hints[(row,col)] == "vertical" or hints[(row,col)] == "both":
            plt.scatter(col, -row, s = size, marker=m[2],c="white")
        if hints[(row,col)] == "horizontal" or hints[(row,col)] == "both":
            plt.scatter(col, -row, s = size, marker=m[1],c="white")
    for row in range(solution_grid.shape[1]):
            for col in range(solution_grid.shape[2]):
                for slice in range(int(solution_grid.shape[0]/2)):
                    plt.scatter(col, -row, s = size, marker='s',c=colors[int(solution_grid[slice,row,col])])
                for slice in range(int(solution_grid.shape[0]/2)):
                    if not solution_grid[slice,row,col]:
                        plt.scatter(col, -row, s = size,c="red", alpha=0)
                    else:
                        plt.scatter(col, -row, s = size, marker=m[slice],c="white")

    plt.xlim(-0.5, solution_grid.shape[2]-0.5)
    plt.ylim(-solution_grid.shape[1]+1,0)
    plt.gca().set_aspect(1, adjustable='datalim')
    plt.gca().tick_params(left=False, bottom=True, labelleft=False, labelbottom=True)
    if write_to_file:
        if start:
            plt.savefig(f"sample_puzzles/puzzle{puzzle_num}.png")
        else:
            plt.savefig(f"sample_solutions/sol{puzzle_num}.png")
    else:
        plt.show()

puzzle_generated = False
while not puzzle_generated:
    if randomize_parameters:
        num_blocked_cols = random.randint(0,4)
        num_starting_pieces = random.randint(0,4)
        num_hints = random.randint(0,7)

    assert num_blocked_cols <= board_cols
    blocked_cols = random.sample(range(board_cols), num_blocked_cols)
    assert num_starting_pieces <= len(pieces) 
    starters = random.sample(range(len(pieces)), num_starting_pieces)

    starting_pieces = []
    for starter in starters:
        piece = pieces[starter]
        selected_placement = random.choice(possible_placements(piece))
        starting_pieces.append([selected_placement])
    
    starter_spots = set()
    for [selected_placement] in starting_pieces:
        orientation, start_row, start_col = selected_placement
        piece_rows = orientation.shape[1]
        piece_cols = orientation.shape[2]
        for row in range(piece_rows):
            for col in range(piece_cols):
                if np.any(orientation[:, row, col]):
                    starter_spots.add((start_row + row, start_col + col))
    num_occupied_by_starters = len(starter_spots)

    all_board_spots = set((r, c) for r in range(board_rows) for c in range(board_cols))
    available_spots = list(all_board_spots - starter_spots)

    assert num_hints <= len(available_spots)
    hint_spots = random.sample(available_spots, num_hints)
    hints = {}
    for spot in hint_spots:
        hints[spot] = random.choice(["solid","horizontal","vertical","both"])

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
        solution_printer = AllSolutions(placements_list,vars_list)
        solver.SearchForAllSolutions(Model, solution_printer)
        if solution_printer.get_num_sols() ==1:
            if messages:
                print("We got one!")
            #plot starting piece configuration
            starting_grid = np.zeros((6, board_rows, board_cols))
            for [(starting_piece,row,col)] in starting_pieces:
                piece_num = piecenum(starting_piece)
                starting_grid[:,row:row+starting_piece.shape[1], col:col+starting_piece.shape[2]] += piece_num * starting_piece
            plot_grid(starting_grid, 1)
            #plot solution
            create_sol_grid(placements_list, vars_list, solver)
            puzzle_generated = True
        else:
            if messages:
                print("This one has multiple solutions.")
    else:
        if messages:
            print("No solution found.")
