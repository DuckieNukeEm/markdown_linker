# Build plan input for claude
Here is the changes I want to make to backlinks. In all cases, confirm each steps before you execute them, keep each function tight and pythonic.

if I have a number period space name colon, Im defining a function. For example (1. this_is_a_function:) I'm telling you I want a function called this_is_a_function and then everything after the colon is what I want it to do.
# A new folder(Subpackage) called sql contains classes and functions to read and write from an SQLight database.
I want a class that does the following called SQLlite
1. takes an input SQLLIGHT_DB_PATH (can be absolute or releative), and checks to see if there is an sqllight database. autocommit needs to be False.
If it's there, user it via connect. If not, it will create a new sqlight database in that location using init_db and then call commit.
It will check checks if the below three tables exists, if they don't. it will create the three tables, then call Commit.
2. read: has a function to read from the tables
    * Takes as input table name, the name of the column used to identify records, and the records to look up using the column name defined before, additonal logic
    * if the record is blank, just reads in the whole table.
    * if the records use used to pull the records is a list, it pulls multiple records
    * if addtional logic is provided, it will apply that lgoic
3. write: writes to a table Takes as input a table name, a way to idenfitiy a record, and what data needs to be written
4. delete: Has a function to delete a record. takes as input a table name, a way to identify the record,
5. update: Has a method to update a record
    * uses 3 and 4, will first delete the record then insert the new record. If the record doesn't exists, will just append it.
6. init_db: And function that initlizes the database
7. read_config: A function the reads everything into a dict from the config table and returns it as a dict
8. Commit: commits all changes.
9. connect: connects to the sql databse
10. sql:  a function that runs custom SQL. Will return results.

I want the a sqllight database to contain the following three tables
1. A table called md_tracker. This table will holds a list off all files,
   * unique_id - varchar(32) - the id of a markdown file listed in the yaml of the markdown files
   * filepath - varchar(512) - relative filepath of each markdown file starting at ROOT_DIR,
   * title - varchar(128) - title listed in the markdown yaml portion
   * creation_datetime - date the markdown file was created (in the yaml header)
   * update_datetime - the date the markdown file was last updated
   * tags - varchar(256) - the list of tags that are in each yaml header of the markdown files
   * links_nbr - int - number of links contained in the markdown file
   * backlinks_nbr - int - number of back links contained in each markdown file
2. table called linkage. Another table that holds the output of all generated crosslinks linkage.py
    * source_id - varchar(32) - id of the markdown file (matches the id from md_tracker). This is the markdown file the contains a link (not in the backlinks section)
    * source_to_target_link - varchar(512) - the link to the the target markdown file, is relative based on ROOT_DIR.
    * target_id - varchar(32) - id of the markdown file, _if it exists!_  (matches the id from md_tracker)
    * status - varchar(32) - if the source_to_target_link is valid (ie, it actually points to markdown file) then shows 'Valid', look at utils.Check_if_exists for possible values.
    * is_backlink - bool - indicates if the source_id link to target_id is, indeed, a backlink! Ie source points _back_ to target via the backlinks section
    * can_backlink - bool - indicator if the target_id has a link in the backlinks section of the markdown document that points back to the source_id and is valid and is_backlink is false.
    * update_datetime - datetime - time the record was updated
3. A third table called config. This tables contains the configurations of the systems.
    * key - text- the confiuration name
    * value - text - the value of the configuration


I want another dataclass called page_db. It's purpose is to connect to the sqllight database via the class in sql (it's a wrapper for the sql class). it has the following functions. Note, the default setting will have autocommit off for anything that "writes" to the table.
--1. create_id: given a list of relative paths and markdown id's, will generate the md5(id||file_path), this equation must match the one used by SQLight
2. pull_backlinks: takes as input a list of id's (from creat_id), will then search through the linkable table and pull all the backlinks (is_backlink = Y and target_id = the id passed to it) it will join it with the md_tracker so the returned results will be a dictionary of dictionarys with in format of {id : { source md path (from md_link) : source md title (from md link)}}
3. update_backlinks: ?????????
4. pull_links: takes as input a list of id's (from creat_id), will then search through the linkable table and pull all links (is_backlink = N and source_Id = the id passed to it) it will join it with the md_tracker so the returned results will be a dictionary of dictionarys with in format of {id : { target md path (from md_link) : target md title (from md link)}}
5. update_links: takes as input source_Id, source_To_target_link, is_backlink, can_backlink, status, and a bool called DEL and will pull that record. Do this all in SQL: If it can't find that record and DEL is True. Do nothing. If it _can_ find that record and DEL is True, delete that record from the table. If DEL is False and can't find that record, _Create_ the record, or if it can, update the record, by setting the target_id to what is returned from md_tracker where target_id is the unique_id and filepath = source_to_target_link. the new update_datetime is when the sytem provided the udpated dateime.
4. pull_md: will take as input UNIQUE_ID and pull all info in md_tracker where UNIQUE_ID matchs the md_tracker.UNIQUE_ID. if UNQIUE_ID is empty or none or blank list, just returns the whole table.
5. update_md: takes as input a create_id id, markdown_id (From yaml), relative_filepath (from page), title (from  yaml stored in page), creation_date (from yaml, stored in page), tags (from yaml), stored in page.
6. add_counts. takes as input a list of unique_ids. for each unique_id will count the link number (select count(1) from linkage where source_id = UNIQUE_ID and is_backlink = False), and backlink number (select count(1) from linkage where source_id = UNIQUE_ID and is_backlink = true), and then run an update on md_tracker (set links_nbr = link number, backlinks_nbr = backlink number from md_tracker where unique_id = UNIQUE_ID).
It will first run pull_backlinks and then count the size of the result, and then pull_links and count the size of the result. It will then find the record of in md_tracker of the id matching to create_id, delete that record, and insert the new record with the new information it was provided, and what it just pulled for links. it will add the update timestamp as well.
6. delete_md: Takes as input a relative path (Relative to ROOT_DIR), and will find the corrispoinding record in the md_tracker and delete that record.
7. Commit: Commit all changes.


# Another folder (Subpackage) called book
Book will have a dataclass. its job is to pull open all markdown fiels that need to be opened (via the markdown class below), and store them, and interact with them.
The dataclass will have the following features.
1. __init__: an initation function, takes a list of markdown files to open. It will hold a dictionary called binding.
2. populate: A function that itterates through the list of markdown files that was passed to it via the __init__, and for each will set the key of binding to be the filepath, and th value will be a page from Markedown that opens the corrispoinding markdown file.
3. pre_weave. takes an optional list of UNIQUE_ID's as input. If the list is populated, will only run on the id's on the list. Generates a dictionary, for each page, populates the key from the UNIQUE_ID, and for each values pulls that pags LINKS.
5. save_updates: goes through the pages and invokes save_to_Disk for each function that has NEED2UPDATE = True.
6. check_ids: Will sort through all the pages and check that each page ID (_not UNIQUE_ID_) is unique. If not, it will flag the pages that aren't unique and raise it to the reader.
7. Validate: Takes a page_db as an input. What it will do is, for each page, call pull_md for that page. It will then compare if unique_Id = page.unique_Id, filepath = page.REL_PATH, title = page.YAML['title], tags = page.YAML['tags]', links_nbr = page.link_count(), and backlinks_nbr = page.link_count(backlinks = TRUE). if _any_ of those are false, _OR_ page_db returns nothing. Then call update_md and pass in all relative details. If
links_nbr != page.link_count() or backlinks_nbr != page.link_count(backlinks = TRUE).

# Another folder(Subpackage) called markdown that can do the following
The following constants are defined:
MARKDOWN_LINK_REGEX = r"\[([^\]]*)\]\(([^)]*\.md)\)"
LINK_REGEX = r"\[([^\]]+)\]\(([^)]+)\)"
MARKDOWN_HEADER_FINDERR = r"title:.*"
BACKLINKS_REGEX = r"# Backlinks\n"
BACKLINKS_SECTION = BACKLINKS_REGEX + r"(.*?)(?=\n# |\Z)"
BACKLINKS_HEADER = "\n" + BACKLINKS_REGEX + "\n\n"
DOCUMENT_FIELDS = {
    "PATH": empty_path(),
    "REL_PATH": "",
    "BACKLINKS": {},
    "BACKLINKS_PATH": [],
    "LINKS": {},
    "LINKS_PATH": [],
    "NEED2UPDATE": False,
    "CONTENT": {'YAML':"", 'CORE':"", 'BACKLINKS':""},
    "YAML":  {},
    "UNIQUE_ID":
}


I want a file called markdown.py that has the dataclass called Page with the fields as defined by DOCUMENT_FIELDS. When page is initated, it needs an absolute path. It will then read in a markdown file using read_markdown (see below) and popualte all of the fields defined by document. it will in order relative_maker, read_markdown, get_yaml, generate_unique_id, split_backlinks, link_finder, and backlink_finder, generate_unique_id
below are the class function it should have:
1. read_markdown: reads in the content of the markdwon file located at the absolute_path and store it in CONTENT['CORE'].
2. relative_maker: that takes the PATH and uses utils.format_rel_path relative to ROOT_DIR and stores the value as REL_PATH.
3. write_markdown: takes a text input, and will write that to the that specified in PATH
4. get_yaml: will invove yaml.pull_yaml passing in the CONTENT. It will overwrite CONTENT['CORE'] with the first outpouf of yaml.pull_yaml, add second output of yaml.pulll to CONTET['YAML'], the third output yaml.pull_yaml into YAML, and if the fourth output is True, will set NEED2UPDATE to True.
3. split_backlinks: that looks at CONTENT['CORE'], and then returns a tuple of two where the first portion is everything before BACKLINKS_REGEX stored in CONTET['CORE'] and the second thing is everything including and after BACKLINKS_REGEX, and stores it in CONTENT['BACKLINKS'].
4. populate_links: invokes link_finder, but passes in CONTENT['CORE']. it will take the output and populate LNKS (will fully overwrite and value there). it will then take all the keys, make them unique, create them as a list and populate (overwrite anyhting already there) LINKS_PATH
4. link_finder: takes a text input and can find all links using LINK_REGEX and returns a dictionary , with the key being the path of the key, and the value being the title the part inside the [ ].
5. link_add: takes a path, a header, and a backlink bool. it will adds it as a key value pair to LINKS (BACKLINKS if backlink is true), and append the value to LINKS_PATH (backlinks_path if backlinks is true) will use util.FORMAT_REL_PATH to ensure the path is relative. sets NEED2UPDATE to True
6. link_del: takes a key, and backlink bool. It will delete the key-value pair from LINKS (BACKLINKS if backlink is true) and the value matching the key in LINKS_PATH (BACKLINKS_PATH is backlinks is true). sets NEED2UPDATE to True
5. backlink_finder: takes CONTET['BACKLINKS'] invokes link_finder and passes in it's text input. it will take the dicitonary output and store it in BACKLINKS (overwrite), it will take the keys, unique them, put them in a list and store them as BACKLINKS_PATH.
7. create_backlink_section: takes BACKLINKS, and creates a list of strings such that the they are set as [value](key), sorted by value. It will then store this list in alphabetical order, and merge the string together, each one a new line and starting with "* ". Then it will prepend "# Backlinks\n". if BACKLINKS is an empty dictionary, will just produce a blank string. This it will stores in CONTENT['BACKLINKS']. it sets NEED2UPDATE to True.
8. save_to_disk: first calls create_backlinks_section. Then appends (by a \n) of CONTENT['YAML'] and CONTENT['CORE'] and CONTENT['BACKLINKS'] into one text string. it will then called write_markdown and save it to the location set in PATH. sets NEED2UPDATE to false.
9. generate_unique_id: takes YAML['id'] and stores it as UNIQUE_ID
10. links_count: Has an option input of backlinks, default to false. If backlinks is true, will return the len(BACKLINKS_PATH), else return len(LINKS_PATH)

# another folder (subpackage) called weave
weave will have functions that book uses to build the crosslinker, as well as confirm if backlinks and links match what is stored in the sqlight database and if they need to be updates.

1. weave: weave takes in a book class, and calles pre_Weave and gets a dictioanry of {UNIQUE_ID: {PATH: TITLE}}, stored as backlinker_dict. It will first take that dictionary and make it a unique list of paths [PATH] called all_links. It will then use page_db and run the following qry to pull the data needed.
```

select --pulls a list of all links that the original pages _point too_ (IE, from SOURCE to Targer)
    mt.unique_id,
    mt.file_path,
    li.*
    from
        md_tracker mt
        left outer join linkage li
            on mt.unique_id = li.source_id
            and is_backlink = False
    where

        mt.unique_Id in (UNIQUE_ID (From the input dictionary))

Union All

select --pulls a list of all pages that point back _IE is a backlink to the source ("source" points back to "target" via" Backlink section)
    mt.unique_id,
    mt.file_path,

    li.*"

    from
        md_tracker mt
        inner join linkage li
            on mt.unique_id = li.target_id
            and is_backlink = True
    where
            mt.unique_Id in (UNIQUE_ID (From the input dictionary))



```
it will then take this result and store it in a variable called RET. Now, here is what will happen. I want you to confirm what this is going to do before you do it. Keep it simple, keep it easy, keep it bare bones. When you build this, break it up into functions to simplify the process. I want the main function weave to go through the backlinker_dict and RET:
    1. for each UNIQUE_ID, PATH in the backlinker_dict
        1. filter RET to is_backlinked = False
            1. See if there is a matching record where unique_Id = RET.UNIQUE_ID and PATH = RET.source_to_target_link
                1. If yes, check if the status using utils.check_if_exists. If the status is _different_ then the return values of utils.check_if_exist. provdie all releavant deatils to a dictionary called "modifiy_link_table"
                2. if not: add all necesary infomration to a dictionar called "add_to_table"
        2. filter RET to is_backlinked = True
            1. see if there is a matching record where backlinger_dict.unique_id = ret.unique_Id and backlinker_dict.PATH = ret.file_path
                1. if yes, do nothing
                2. if not: add all necessary infroatiom to a dctionary called 'add_to_link_table_backlinks"
    2. for each Unique_id, source_to_target_link in RET
        1. filter RET to is_backlinked = False
            1.see if there is a matching record where RET.Unique_id = backlinker_dict.unique_id and Ret.source_to_target_link = backlinker_dict.PATH
                1.if yes, do nothing
                2. if not, add all necessary infromation to a dctionary called 'delete_from_link_table'
        2. filter RET to is BACKLINKED = True
            1. see if there is a matching record where backlinger_dict.unique_id = ret.unique_id and backlinker_dict.PATH = ret.file_path
                1. if yes, do nothing
                2. if not, add all necessary infromation to a dictionary called 'delete_from_link_table_backlinks
    3. Now we need to go through and update all necessary information.
        3. for each recoed in "modifiy_link_table"
            1.call page_db.update_links (this is a modify)
        2. for each record in "add_to_table":
            1. calls utils.Check_if_exists. The first return value of tuple will then be used to define the status for 3 (next)
            2. call page_db.update_links (this is an add)
            3. if the returned tuple from 1 is of an internet type, scan through add_to_link_table_backlinks and then delete any matching records. An internet site _will not_ point back to it.
        3. for each record in "add_to_link_Table_backlinks"
            1. calls utils.check_if_exists
            1. add the backlink to the appropoarte page using PATH (open the page if it is not open), it will invoke PAGE.link_add and set backlinks = True
            1. call page.db.update_links (this is an add)
        4. for each recoed in "delete_from_link_table"
            1. call page_db to update_links to remove the link
        5. for each record in "delete_from_link_table_backlinks
            1. go to the given Page of Book (using source_id, opening the file if necessary) and then will link_del the source_to_target_link setting backlinks = True.
            2. call page_db to update_Backlinks to remove the baklink at given file_path.
    4. finally, it will invoke Book.save_updates and then page_db.commit.



2. Remove_strand: This function takes a list of Unique_id, and then runs the same quesry as above, stored in RET. It will then do the following:
    1. Set ret.is_backlink = True.
        1. for each UNIQUE_ID, source_to_target_link,
            1.determine if it is a valid source_to_target_link (using util.check_if_Exits), if so, then it will go to the Page of Book (opening the file if necessary) using the path of file_path, and then will link_del the source_to_target_link setting backlinks = True.
        2. call page_db.update_backlinks to remove the given target_id and source to target from the target file.
    2. set ret.is_backlink = False.
        1. call page.db_update_links to remove all links listed where source_id = unique_id
    3. book.save_updates
    4. page_db.commit()


# another folder (Subpackage) called yaml
The following constanst are defined:

META_FIELDS = [
    "id",
    "title",
    "description",
    "published",
    "date",
    "tages",
    "editor",
    "datecreated"",
    "backlink",
    "lock":
]

I want a file that does the following.
1. yaml_splitter: It takes as input text, and splits the text into the yaml portion and everything. The yaml portions is identified by the text starting with '---' and ends with '---', it returns the yaml portion adn everything else as tuple of 2
2. yalm_to_dict: it takes the yaml portion (from above) and converts it a key value pair. It does this by first looping through a list called YAML_FIELDS and see if the values are in there. If there are still addtional values inthe yalm, it will just add as a key-value pair. It will return a dict and a bool. if it doesn't find the following keys:
    * id: md5 hash of the current system datetime
    * lock: set to False
    * backlink: set to True
If it has to madd any of those keys, it will return the bool as TRUE, if it doesn't have ot modifiy any of those keys, the key return bool will be FALSE.
3. dict_to_yaml: It will take a dict and conver it to a text that starts with "---" has a new line for each key value pair, with the format as key: value. then ends in '---'. It does it in order of the META_FIELDS, and then any addtional fields still in the dictionary are added at the end but before the '---'. it returns a text
4. pull_yaml. Will take a string as input and then invoke, in order yaml_splitter, takes only the first output, and passes that to yalm_to_dict, and then returns, as a four of three: The second output of yaml_splitter, the first output of yaml_to_dict passed through dict_to_yaml,  the first output of yaml_to_dict , and the bool of yaml_to_dict.

# another folder (subpackage) utils
it's just a bunch of utilities/functions the centralizes reooccuring function in a central location.

1. Check_if_exists: Takes a path. If the path starts with 'http' or 's3:' or something else that points to an internate aspect, will return ("http" (or s3, or whatever is the right thing it calles on the internet), PATH). It will then check if the path is a filesystem path, and if it's an aboslute filesystem path, will adjust it to be relative to ROOT_DIR. It will then check if the file exists. If it does will return ("Valid", PATH). If the path _does not exist_, it will return ("Broken", PATH). If the path _is not_ a filesystem, or a internet path, it will return ("Other", PATH).
2. format_rel_path: takes a path and formats it to the relative path (root to ROOT_DIR) and returns the relative path.
4. format_abs_path: takes a path that is relative to ROOT_DIR, and converts it to be an aboslute path.
3. list_files: will recusivley search down for a list of absolute paths (converting, if need by, by format_abs_path), and return all files that exists under that given directory. Can take an book input of is_markdown, if ture will only return a list of only markdown files, if is_htlm, will return a list that is only html (if both are true, will return a list of both htlm and markdown files)

# Main
this is a main function, the one that orchastrates all the work and is what i sinvoked to "run" this program.
It takes the following input
* ROOT_DIR: The root directory that everything is releative too.
* SQLLIGHT_DB_PATH: The path that the SQLight database will live
* MARKDOWN_LIST: a list of paths (Either aboslute or releative to ROOT_DIR) of markdown files to opperate on. Can be empty,
* VALIDATE_DATABASE: a bool to validate that the database matches what is seen in ROOT_DIR. will set MARKDOWN_LIST to empty.

What Main should do is:
1. call SQLlite class and pass in SQLLIGHT_DB_PATH.
2. If VALIDATE_DATABASE, will set MARKEDON_LIST to be empty
2. if MARKDOWN_LIST is empty or blank, will call utils list_file at ROOT_DIR and populate MARKDOWN_LIST.
3. Initate Book and then pass it the list from MARKDOWN_LIST and calles populate.
4. Calls weave and pass book to it.
5. calls book.save_updates
6. closese Book
7. ends

